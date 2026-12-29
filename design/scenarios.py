"""Read-only assertions on invented test projections. No production ETL or source calls."""
import re

from contract import HOME, load, require

# These are independently specified expected values, not measured HAPI results.
# Every projection follows its table's types. Unused columns are deliberately omitted.
FIXTURES = {
    "ops_batch": ("resource_type batch_id source_system state entries_seen inserted_rows replay_rows rejected_entries distinct_identified_versions missing_id_entries repeated_version_entries", """
        ('ExplanationOfBenefit','run','demo','COMPLETE',6,5,1,0,5,0,1),
        ('Patient','run','demo','COMPLETE',2,2,0,0,2,0,0),
        ('Encounter','run','demo','COMPLETE',3,3,0,0,3,0,0),
        ('Claim','run','demo','COMPLETE',1,1,0,0,1,0,0),
        ('Coverage','run','demo','COMPLETE',2,1,0,1,1,1,0)"""),
    "ops_release": ("batch_id source_system", "('run','demo')"),
    "review_current_eob": ("bronze_key", "('ba'),('bb'),('bc'),('bd'),('be')"),
    "dq_quarantine": ("bronze_key resource_type entity_path",
                      "('bd','ExplanationOfBenefit','$'),('bc','ExplanationOfBenefit','$.item[1]')"),
    "dq_issue": ("bronze_key resource_type entity_path rule_code",
                 "('be','ExplanationOfBenefit','$','OUT_OF_SCOPE_USE')"),
    "silver_claim": ("eob_key billing_month status outcome claim_type patient_key financial_scope payment_date bronze_key", """
        ('a','2025-02','active','complete','oral','p',true,'2025-03-01','ba'),
        ('b','2025-02','active','complete','oral','p',true,null,'bb'),
        ('c','UNKNOWN','active','complete','professional',null,true,null,'bc')"""),
    "silver_claim_line": ("eob_key line_sequence service_month service_group", """
        ('a',1,'2025-01','TEST_A'), ('a',2,'2025-01','TEST_B'),
        ('c',1,'UNKNOWN','UNMAPPED')"""),
    "silver_claim_coverage": ("eob_key coverage_key", "('a','a#cov'),('b','b#cov'),('c',null)"),
    "silver_coverage": ("coverage_key origin owner_eob_key",
                        "('a#cov','CONTAINED','a'),('b#cov','CONTAINED','b')"),
    "silver_encounter": ("encounter_key patient_key status",
                         "('e1','p','finished'),('e2','p','cancelled'),('e3','q','finished')"),
    "silver_amount": ("eob_key amount_scope metric_code currency amount_value eligibility", """
        ('a','HEADER','SUBMITTED','USD',100.00,'INCLUDE'),
        ('a','HEADER','REPORTED_PAYMENT','USD',70.125,'INCLUDE'),
        ('a','LINE','SUBMITTED','USD',60.00,'INCLUDE'),
        ('a','LINE','SUBMITTED','USD',40.00,'INCLUDE'),
        ('b','HEADER','REPORTED_PAYMENT','USD',0.00,'INCLUDE'),
        ('c','HEADER','SUBMITTED','INR',100.00,'INCLUDE'),
        ('c','HEADER','UNMAPPED','USD',11.00,'REVIEW')"""),
    "gold_claims_summary": ("billing_month status outcome claim_type eob_count finance_scope_count",
                            "('2025-02','active','complete','oral',2,2),('UNKNOWN','active','complete','professional',1,1)"),
    "gold_monthly_expenditure": ("billing_month metric_code currency total_value observed_eobs zero_eobs dated_payments", """
        ('2025-02','REPORTED_PAYMENT','USD',70.125,2,1,1),
        ('2025-02','SUBMITTED','USD',100.00,1,0,0),
        ('UNKNOWN','SUBMITTED','INR',100.00,1,0,0)"""),
    "gold_service_category": ("service_month service_group line_count distinct_eobs",
                              "('2025-01','TEST_A',1,1),('2025-01','TEST_B',1,1),('UNKNOWN','UNMAPPED',1,1)"),
    "gold_provider_analytics": ("billing_month provider_type provider_alias active_eobs",
                                "('2025-02','Organization','PROV-1',2),('UNKNOWN','UNKNOWN','UNLINKED',1)"),
    "gold_patient_utilization": ("patient_key active_eobs encounter_count", "('p',2,1),('q',0,1)"),
    "gold_claims_data_quality": ("rule_code affected denominator rate",
                                "('TEST_MISSING',1,3,0.3333333333),('TEST_EMPTY',0,0,null)"),
}

# One deliberate corruption for each check. The named check must catch the error.
FAULTS = {
    "bronze_window": ("ops_batch", "6,5,1,0,5,0,1", "6,4,1,0,5,0,1"),
    "current_eob_disposition": ("dq_quarantine", "'bd'", "'ba'"),
    "header_keys": ("silver_claim", "'c','UNKNOWN'", "'a','UNKNOWN'"),
    "line_keys": ("silver_claim_line", "'a',2", "'a',1"),
    "line_parents": ("silver_claim_line", "'c',1", "'orphan',1"),
    "coverage_owner": ("silver_claim_coverage", "'b','b#cov'", "'b','a#cov'"),
    "one_header_amount": ("silver_amount", "'LINE','SUBMITTED'", "'HEADER','SUBMITTED'"),
    "header_summary": ("gold_claims_summary", "'oral',2,2", "'oral',1,1"),
    "money_by_month": ("gold_monthly_expenditure", "70.125", "140.25"),
    "service_lines": ("gold_service_category", "'TEST_B',1,1", "'TEST_B',2,1"),
    "provider_volume": ("gold_provider_analytics", "'UNLINKED',1", "'UNLINKED',0"),
    "patient_utilization": ("gold_patient_utilization", "'p',2,1", "'p',2,2"),
    "quality_fractions": ("gold_claims_data_quality", "0,0,null", "0,0,0.0"),
}


def queries():
    text = (HOME / "sql/checks.sql").read_text(encoding="utf-8")
    portions = re.split(r"^-- check: (\w+)\s*$", text, flags=re.M)
    return {name: sql.strip().rstrip(";") for name, sql in zip(portions[1::2], portions[2::2])}


def check_examples(spark):
    tables = load()
    checks = queries()
    require(checks.keys() == FAULTS.keys(), "Every query needs one negative control")

    def project(table, change=None):
        names, values = FIXTURES[table]
        if change:
            original, replacement = change
            require(original in values, table + " fault not applied")
            values = values.replace(original, replacement, 1)
        columns = tables["bronze_eob" if table == "review_current_eob" else table]["columns"]
        exprs = [f"CAST(`{k}` AS {columns[k]['type']}) AS `{k}`" for k in names.split()]
        projection = "" if table == "ops_batch" else "'TEST' AS snapshot_id, "
        q = "SELECT " + projection + ", ".join(exprs)
        q += " FROM VALUES " + values + " AS v(" + ",".join(names.split()) + ")"
        spark.sql(q).createOrReplaceTempView(table)

    for name in FIXTURES:
        project(name)
    for name, sql in checks.items():
        def discrepancies():
            return spark.sql(sql, args={"snapshot_id": "TEST"}).limit(1).count()
        require(discrepancies() == 0, name + " rejected the valid fixture")
        table, old, new = FAULTS[name]
        project(table, (old, new))
        require(discrepancies() == 1, name + " missed a deliberate fault")
        project(table)
        print("PASS  Spark SQL", name, "valid and fault cases", flush=True)
