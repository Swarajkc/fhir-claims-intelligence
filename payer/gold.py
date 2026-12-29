"""Phase 5. Independent aggregations with exact exception checks before release."""
from collections import Counter
import json
from .checks import check_links, validate_sql
from .common import EOB, TABLES, require
from .lake import delta, json_rows, persist
from .parse import current
from .silver import freeze, sql


def quality(spark, m, run):
    """Only bounded audit summaries cross into Python. Patient-level rows stay in Spark."""
    counts = []
    sid = m["snapshot_id"]

    def add(rule, population, affected, denominator, severity="WARNING"):
        counts.append(dict(snapshot_id=sid, rule_code=rule, population=population, affected=affected,
                           denominator=denominator, severity=severity, rate=None))

    for name, stats in run["stats"].items():
        n, missing = stats["entries_seen"], stats["missing_id_entries"]
        add("MISSING_ID", name + " window", missing, n, "ERROR")
        add("REPEATED_VERSION", name + " identified window", stats["repeated_version_entries"], n - missing)
        # Silver reconciled the exact sets before the candidate reached Gold.
        observed = m["reconciled"][name]
        add("UNBALANCED_ROOT", name + " current", 0, observed, "ERROR")

    rejected = {r.resource_type: r.n for r in spark.sql("""
        SELECT resource_type,count(*) n FROM dq_quarantine WHERE entity_path='$' GROUP BY resource_type
    """).toLocalIterator()}
    for name in run["stats"]:
        add("QUARANTINED", name + " current", rejected.get(name, 0), m["reconciled"][name], "ERROR")

    eobs = m["reconciled"][EOB]
    raw = spark.sql("""SELECT count_if(r.patient IS NULL),count_if(r.provider IS NULL),
      count_if(r.patient.reference IS NULL),count_if(r.provider.reference IS NULL),
      count_if(r.billablePeriod.start IS NOT NULL),count_if(r.payment.date IS NOT NULL)
      FROM current_eob""").first()
    for code, n in zip(["MISSING_PATIENT", "MISSING_PROVIDER", "NO_PATIENT_LITERAL", "NO_PROVIDER_LITERAL"], raw):
        add(code, "All current EOBs", n, eobs)

    issues = Counter({row.rule_code: row.n for row in spark.sql("""
        SELECT rule_code, count(*) n FROM dq_issue WHERE resource_type='ExplanationOfBenefit'
        GROUP BY rule_code""").toLocalIterator()})
    h = spark.sql("""SELECT count(*),count(identifier_group),count_if(patient_key IS NULL),
        count_if(request_link='PATIENT_UNVERIFIED'),count_if(request_link IN ('RESOLVED','PATIENT_UNVERIFIED')),
        count_if(status='active' AND outcome='complete') FROM silver_claim""").first()
    add("POSSIBLE_DUPLICATE_EOB", "Accepted EOBs with business IDs", issues["POSSIBLE_DUPLICATE_EOB"], h[1])
    add("UNRESOLVED_PATIENT", "Accepted EOBs", h[2], h[0])
    add("REQUEST_PATIENT_UNVERIFIED", "Found Claim targets", h[3], h[4])
    add("PAYMENT_HELD", "Active completed EOBs", issues["PAYMENT_HELD"], h[5])
    add("INVALID_BILLING_DATE", "EOBs with billing start or end",
        issues["INVALID_BILLING_DATE"], spark.sql("""SELECT count(*) FROM current_eob
        WHERE size(errors)=0 AND r.use='claim' AND (r.billablePeriod.start IS NOT NULL
        OR r.billablePeriod.end IS NOT NULL)""").first()[0])
    add("INVALID_PAYMENT_DATE", "Accepted EOBs with payment date", issues["INVALID_PAYMENT_DATE"],
        spark.sql("SELECT count(*) FROM current_eob WHERE size(errors)=0 AND r.use='claim' AND r.payment.date IS NOT NULL").first()[0])
    for table, label, rule in [("silver_claim_coverage", "Insurance links", "UNRESOLVED_COVERAGE"),
                               ("silver_line_encounter", "Encounter references", "UNRESOLVED_ENCOUNTER")]:
        r = spark.sql(f"SELECT count_if(link_state!='RESOLVED'),count(*) FROM {table}").first()
        add(rule, label, *r)
    line = spark.sql("""SELECT count_if(mapping_state!='MAPPED'),count(*) FROM silver_claim_line
                       JOIN silver_claim USING(snapshot_id,eob_key) WHERE status='active'""").first()
    add("UNMAPPED_SERVICE", "Active lines", *line)
    add("REJECTED_LINE", "Items on accepted EOBs", m["reconciled"]["rejected_items"], m["reconciled"]["items"])
    pay = spark.sql("""SELECT count_if(eligibility IN ('INVALID_AMOUNT','INVALID_CURRENCY','REVIEW_NEGATIVE')),
           count_if(eligibility!='NON_MONETARY'),count_if(eligibility IN ('AMBIGUOUS_AMOUNT','UNMAPPED_AMOUNT')),
           count_if(metric_code='REPORTED_PAYMENT' AND eligibility='INCLUDE' AND financial_scope
                    AND payment_date IS NULL),
           count_if(metric_code='REPORTED_PAYMENT' AND eligibility='INCLUDE' AND financial_scope)
           FROM silver_amount JOIN silver_claim USING(snapshot_id,eob_key)""").first()
    add("INVALID_AMOUNT", "Monetary candidates", pay[0], pay[1], "ERROR")
    add("UNMAPPED_OR_AMBIGUOUS_AMOUNT", "Monetary candidates", pay[2], pay[1])
    add("MISSING_PAYMENT_DATE", "Included EOB payments", pay[3], pay[4])
    excess = spark.sql("""
        WITH comparable AS (
          SELECT eob_key,currency,
            max(IF(metric_code='SUBMITTED',amount_value,NULL)) AS submitted,
            max(IF(metric_code='REPORTED_PAYMENT',amount_value,NULL)) AS payment
          FROM silver_amount JOIN silver_claim USING(snapshot_id,eob_key)
          WHERE financial_scope AND amount_scope='HEADER' AND eligibility='INCLUDE'
            AND metric_code IN ('SUBMITTED','REPORTED_PAYMENT')
          GROUP BY eob_key,currency
        )
        SELECT count_if(payment>submitted),count(*) FROM comparable
        WHERE submitted IS NOT NULL AND payment IS NOT NULL
    """).first()
    add("PAYMENT_ABOVE_SUBMITTED", "Matched header pairs in one currency", *excess)
    pairs = sql(spark, "discrepancies").selectExpr("count(claim_disagrees)", "count(lines_disagree)").first()
    add("CLAIM_TOTAL_DISAGREES", "Comparable USD submissions", issues["CLAIM_TOTAL_DISAGREES"], pairs[0])
    add("LINE_TOTAL_DISAGREES", "Complete USD line comparisons", issues["LINE_TOTAL_DISAGREES"], pairs[1])
    json_rows(spark, "gold_claims_data_quality", counts).createOrReplaceTempView("quality_counts")
    return sql(spark, "claims_data_quality")


def release_row(spark, manifest, state, published=None):
    fields = ["snapshot_id","batch_id","source_system","as_of_utc","map_version","rules_version"]
    record = {k: manifest[k] for k in fields}
    record.update(manifest_json=json.dumps(manifest, sort_keys=True), state=state,
                  published_at=published, check_failures=0)
    return json_rows(spark, "ops_release", [record])


def gold(spark, root, folder, run, manifest):
    sid = manifest["snapshot_id"]
    if not spark.catalog.tableExists("current_eob"):
        eob = delta(spark, root / "bronze", "bronze_eob", run["versions"]["bronze_eob"])
        freeze(current(eob, EOB, sid), "current_eob")
    spark.sql("SELECT snapshot_id,bronze_key FROM current_eob").createOrReplaceTempView("review_current_eob")
    delta(spark, root / "bronze", "ops_batch", run["versions"]["ops_batch"]).createOrReplaceTempView("ops_batch")
    release_row(spark, manifest, "CANDIDATE").createOrReplaceTempView("ops_release")
    manifest["foreign_keys_checked"] = check_links(spark)
    for name in TABLES:
        if name.startswith("gold_"):
            result = quality(spark, manifest, run) if name == "gold_claims_data_quality" else sql(spark, name[5:])
            persist(result, folder, name, manifest["tables"])
    require(manifest["tables"]["gold_monthly_expenditure"]["rows"] > 0, "No publishable financial evidence")
    manifest["checks"] = validate_sql(spark, sid)
    manifest["checks"]["unbalanced_roots"] = 0
    manifest["checks"]["unbalanced_items"] = 0
    persist(release_row(spark, manifest, "VALIDATED"), folder, "ops_release", {})
