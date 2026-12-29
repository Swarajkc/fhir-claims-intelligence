"""Silver transformations. Each temporary view belongs to one pinned snapshot."""
import csv
import logging
from functools import reduce
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql import functions as F, Window

from .common import CONFIG, EOB, HOME, TYPES, TABLES, now, require
from .lake import delta, persist, json_rows
from .parse import (PROVIDERS, CODES, cal_day, current, invalid_date, month, normalize,
                    number, reasons, state, timestamp, valid_money, with_patient)

HERE = Path(__file__).parent
log = logging.getLogger("claims")


def freeze(df, name=None):
    # Truncate large nested query plans between independent FHIR branches.
    out = df.localCheckpoint(eager=True, storageLevel=StorageLevel.MEMORY_AND_DISK)
    if name:
        out.createOrReplaceTempView(name)
    return out


def sql(spark, name):
    return spark.sql((HERE / "sql" / (name + ".sql")).read_text(encoding="utf8"))


def period(df, begin, end, prefix):
    a, b = cal_day(begin), cal_day(end)
    bad = F.coalesce(invalid_date(begin) | invalid_date(end) | (b < a), F.lit(False))
    return (df.withColumn("bad_period", bad)
            .withColumn(prefix + "_start", F.when(~bad, a))
            .withColumn(prefix + "_end", F.when(~bad, b))
            .withColumn("month_value", F.when(bad, "UNKNOWN").otherwise(month(begin, a))))


class Silver:
    def __init__(self, spark, root, folder, run, manifest):
        self.s, self.root, self.folder, self.run = spark, root, folder, run
        self.sid = manifest["snapshot_id"]
        self.tables = manifest["tables"]
        self.issues = []
        self.current = {}
        self.valid = {}

    def write(self, name, df):
        return persist(df, self.folder, name, self.tables)

    def flag(self, df, tests, path="'$'", disposition="FLAG", kind=EOB):
        rules = reasons(*tests) if isinstance(tests, list) else tests
        self.issues.append(df.select("bronze_key", F.lit(kind).alias("resource_type"),
                                     F.expr(path).alias("entity_path"),
                                     F.lit(disposition).alias("disposition"),
                                     F.explode(rules).alias("rule_code")))

    def load(self):
        for kind, name in TYPES.items():
            raw = delta(self.s, self.root / "bronze", name, self.run["versions"][name])
            cur = freeze(current(raw, kind, self.sid), "current_" + name[7:])
            self.current[kind] = cur
            self.flag(cur, F.col("errors"), disposition="REJECT", kind=kind)
            self.flag(cur, [("source_updated_at IS NULL", "INVALID_UPDATED")], kind=kind)
            ok = cur.where("size(errors)=0")
            if kind == EOB:
                cur.select("snapshot_id", "bronze_key").createOrReplaceTempView("review_current_eob")
                self.flag(ok, [("r.use <> 'claim'", "OUT_OF_SCOPE_USE")], disposition="OUT_OF_SCOPE")
                ok = ok.where("r.use='claim'")
            self.valid[kind] = ok
            log.info("Parsed current %s", kind)
        with (HOME / "config/services.csv").open(encoding="utf8") as f:
            mapping = [dict(x, map_version=CONFIG["map_version"], reviewed_on="2026-12-23",
                            source_url="https://bluebutton.cms.gov/resources/variables/line_cms_type_srvc_cd/")
                       for x in csv.DictReader(f)]
        self.write("ref_service_category", json_rows(self.s, "ref_service_category", mapping))

    def entities(self):
        base = ["snapshot_id", "source_system", "bronze_key", "resource_id"]
        self.write("silver_patient", self.valid["Patient"].selectExpr(*base, "k AS patient_key", "r.active"))
        q = with_patient(self.valid["Claim"], "r.patient", self.s)
        q = freeze(q.withColumn("submitted_value", valid_money("r.total")))
        self.flag(q, [(invalid_date("r.created"), "INVALID_DATE"),
                      ("r.total is not null and submitted_value is null", "INVALID_AMOUNT"),
                      ("patient_link!='RESOLVED'", "UNRESOLVED_PATIENT")], kind="Claim")
        self.write("silver_claim_request", q.select(
            *base, F.col("k").alias("request_key"), "patient_key", "patient_link",
            normalize("r.provider", PROVIDERS).alias("provider_ref"), "r.status",
            F.col("r.use").alias("use_code"), timestamp("r.created").alias("created_at"),
            "submitted_value", "r.total.currency"))
        v = with_patient(self.valid["Encounter"], "r.subject", self.s)
        v = freeze(period(v, "r.period.start", "r.period.end", "visit"))
        self.flag(v, [("bad_period", "INVALID_DATE"), ("patient_link!='RESOLVED'", "UNRESOLVED_PATIENT")],
                  kind="Encounter")
        self.write("silver_encounter", v.select(
            *base, F.col("k").alias("encounter_key"), "patient_key", F.col("patient_link").alias("subject_link"),
            "r.status", F.col("r.class.system").alias("class_system"), F.col("r.class.code").alias("class_code"),
            F.when(~F.col("bad_period"), timestamp("r.period.start")).alias("start_ts"),
            F.when(~F.col("bad_period"), timestamp("r.period.end")).alias("end_ts"),
            normalize("r.serviceProvider", "Organization").alias("service_provider_ref")))
        h = with_patient(self.valid[EOB], "r.patient", self.s)
        h = period(h, "r.billablePeriod.start", "r.billablePeriod.end", "billable")
        h = h.withColumnRenamed("month_value", "billing_month")
        for stem, field, target in [("request", "r.claim", "Claim"), ("insurer", "r.insurer", "Organization"),
                                    ("provider", "r.provider", PROVIDERS)]:
            token = normalize(field, target)
            h = (h.withColumn(stem + "_ref", token)
                 .withColumn(stem + ("_state" if stem == "request" else "_link"), state(field, token)))
        h = (h.withColumn("payment_date", cal_day("r.payment.date"))
             .withColumn("created_at", timestamp("r.created"))
             .withColumn("ids", F.expr("""array_sort(array_distinct(filter(r.identifier,
                  x -> length(trim(x.system))>0 AND length(trim(x.value))>0)))""")))
        self.headers = freeze(h, "eob_input")
        self.flag(self.headers, [("bad_period", "INVALID_BILLING_DATE"),
                                 (invalid_date("r.payment.date"), "INVALID_PAYMENT_DATE"),
                                 ("patient_link != 'RESOLVED'", "UNRESOLVED_PATIENT"),
                                 ("provider_ref IS NULL", "NO_PROVIDER_LITERAL"),
                                 ("size(filter(r.insurance,x->x.focal=true))!=1", "INVALID_FOCAL_COUNT"),
                                 ("size(r.addItem)>0 OR exists(r.item,x->size(x.detail)>0)", "UNMODELED_DETAIL")])
        claims = self.write("silver_claim", sql(self.s, "headers"))
        self.flag(claims, [("request_link in ('NOT_LOADED','PATIENT_UNVERIFIED')", "UNRESOLVED_CLAIM"),
                           ("status='active' AND outcome='complete' AND NOT financial_scope", "PAYMENT_HELD")])
        self.flag(claims.withColumn("multiplicity", F.count("*").over(Window.partitionBy("identifier_group"))),
                  [("identifier_group is not null and multiplicity>1", "POSSIBLE_DUPLICATE_EOB")])

    def coverage(self):
        fields = ["snapshot_id", "source_system", "bronze_key"]
        stand = self.valid["Coverage"].selectExpr(
            *fields, "resource_id", "k AS coverage_key", "cast(null as string) AS owner_eob_key",
            "'STANDALONE' AS origin", "r")
        embedded = (self.headers.selectExpr(*fields, "k AS owner_eob_key", "posexplode(r.contained) AS (pos,r)")
                    .filter("r.resourceType='Coverage'")
                    .withColumn("resource_id", F.col("r.id"))
                    .withColumn("coverage_key", F.concat_ws("#", "owner_eob_key", "resource_id"))
                    .withColumn("origin", F.lit("CONTAINED"))
                    .withColumn("copies", F.count("*").over(Window.partitionBy("coverage_key")))
                    .withColumn("invalid", F.expr("""r.id is null or not (r.id rlike '^[A-Za-z0-9.-]{1,64}$')
                      or r.status is null or r.beneficiary is null or coalesce(size(r.payor),0)=0 or copies>1""")))
        self.flag(embedded, [("invalid", "INVALID_CONTAINED_COVERAGE")],
                  "concat('$.contained[',pos,']')", "REJECT")
        embedded = embedded.filter("NOT invalid").drop("pos", "copies", "invalid").withColumn(
            "r", F.col("r").dropFields("resourceType"))
        cov = with_patient(stand.unionByName(embedded, allowMissingColumns=True), "r.beneficiary", self.s)
        cov = freeze(period(cov, "r.period.start", "r.period.end", "period"))
        self.flag(cov.where("origin='STANDALONE'"), [("bad_period", "INVALID_DATE")], kind="Coverage")
        self.flag(cov.where("origin='CONTAINED'"), [("bad_period", "INVALID_DATE")],
                  "concat('$.contained#',resource_id)")
        c = self.write("silver_coverage", cov.selectExpr(*fields, "resource_id", "coverage_key",
             "owner_eob_key", "origin", "patient_key", "patient_link AS beneficiary_link",
             "r.status", "r.type.coding AS coverage_type", "transform(r.payor,x->x.reference) AS payor_refs",
             "period_start", "period_end"))
        b = self.headers.selectExpr(*fields, "k AS eob_key", "patient_key",
                                    "posexplode(r.insurance) AS (insurance_pos,x)")
        token = normalize("x.coverage", "Coverage")
        b = b.withColumn("target", F.when(F.col("x.coverage.reference").startswith("#"),
                          F.concat("eob_key", "x.coverage.reference")).otherwise(
                          F.concat("source_system", F.lit("|"), token)))
        lookup = c.selectExpr("coverage_key AS target", "patient_key AS owner")
        b = freeze(b.join(lookup, "target", "left")
                   .withColumn("link_state", F.when(F.col("owner") == F.col("patient_key"), "RESOLVED")
                               .when(F.col("owner").isNotNull(), "PATIENT_MISMATCH")
                               .when(F.col("target").isNotNull(), "NOT_VERIFIED")
                               .otherwise(state("x.coverage", token))))
        self.flag(b, [("link_state!='RESOLVED'", "UNRESOLVED_COVERAGE")],
                  "concat('$.insurance[',insurance_pos,']')")
        self.write("silver_claim_coverage", b.selectExpr("snapshot_id", "eob_key", "insurance_pos",
                   "x.focal", "if(link_state='RESOLVED',target,null) AS coverage_key", "link_state"))

    def lines(self):
        items = self.headers.selectExpr("snapshot_id", "source_system", "bronze_key", "patient_key",
                                        "k AS eob_key", "posexplode(r.item) AS (pos,item)")
        window = Window.partitionBy("eob_key", "line_sequence")
        items = (items.withColumn("line_sequence", F.col("item.sequence"))
                 .withColumn("copies", F.count("*").over(window))
                 .withColumn("line_path", F.expr("concat('$.item[',pos,']')"))
                 .withColumn("errors", reasons(
                     ("line_sequence is null or line_sequence < 1", "INVALID_SEQUENCE"),
                     ("copies>1", "DUPLICATE_SEQUENCE"), ("item.productOrService is null", "MISSING_SERVICE"))))
        self.flag(items, F.col("errors"), "line_path", "REJECT")
        l = items.filter("size(errors)=0").withColumn("start", F.coalesce("item.servicedDate", "item.servicedPeriod.start"))
        l = (period(l, "start", "item.servicedPeriod.end", "service")
             .withColumnRenamed("month_value", "service_month")
             .withColumn("quantity", number("item.quantity.value"))
             .withColumn("net_value", valid_money("item.net")))
        self.items = freeze(l, "line_input")
        self.flag(self.items, [("bad_period","INVALID_SERVICE_DATE"),
                  ("net_value is null and item.net is not null","INVALID_LINE_NET")], "line_path")
        lines = self.write("silver_claim_line", sql(self.s, "lines"))
        self.flag(lines.join(self.items.select("eob_key", "line_sequence", "bronze_key", "line_path"),
                             ["eob_key", "line_sequence"]), [("mapping_state!='MAPPED'", "UNMAPPED_SERVICE")], "line_path")
        b = self.items.selectExpr("snapshot_id", "source_system", "bronze_key", "eob_key", "line_sequence",
                                  "patient_key", "line_path", "posexplode(item.encounter) AS (ref_pos,x)")
        token = normalize("x", "Encounter")
        e = self.s.table("silver_encounter").selectExpr("encounter_key AS target", "patient_key AS owner")
        b = freeze(b.withColumn("target", F.concat("source_system", F.lit("|"), token)).join(e, "target", "left")
                   .withColumn("link_state", F.when(F.col("owner") == F.col("patient_key"), "RESOLVED")
                               .when(F.col("owner").isNotNull(), "PATIENT_MISMATCH")
                               .when(F.col("target").isNotNull(), "NOT_VERIFIED").otherwise(state("x", token))))
        self.flag(b, [("link_state!='RESOLVED'", "UNRESOLVED_ENCOUNTER")],
                  "concat(line_path,'.encounter[',ref_pos,']')")
        self.write("silver_line_encounter", b.selectExpr("snapshot_id", "eob_key", "line_sequence", "ref_pos",
                   "if(link_state='RESOLVED',target,null) AS encounter_key", "link_state"))

    def money(self):
        df = sql(self.s, "amounts")
        group = Window.partitionBy("eob_key", "amount_scope", "line_sequence", "metric_code", "currency")
        df = (df.withColumn("amount_value", number("raw_value"))
              .withColumn("copies", F.count("*").over(group))
              .withColumn("eligibility",
                  F.when(~F.col("has_money") & F.col("source_path").contains("adjudication"), "NON_MONETARY")
                  .when(F.col("amount_value").isNull(), "INVALID_AMOUNT")
                  .when(F.col("currency").isNull() | ~F.col("currency").isin(CONFIG["currencies"]), "INVALID_CURRENCY")
                  .when(F.col("amount_value") < 0, "REVIEW_NEGATIVE")
                  .when(F.col("metric_code").isin("UNMAPPED", "AMBIGUOUS"), "UNMAPPED_AMOUNT")
                  .when(F.col("copies") > 1, "AMBIGUOUS_AMOUNT")
                  .otherwise("INCLUDE")))
        df = freeze(df)
        # Reviewable data stays in Silver. Invalid monetary values also get a quarantine pointer.
        self.flag(df, [("eligibility='INVALID_AMOUNT'", "INVALID_AMOUNT"),
                       ("eligibility='INVALID_CURRENCY'", "INVALID_CURRENCY")], "source_path", "REJECT")
        self.flag(df, [(f"eligibility='{code}'", code) for code in
                       ["REVIEW_NEGATIVE", "UNMAPPED_AMOUNT", "AMBIGUOUS_AMOUNT"]], "source_path")
        self.write("silver_amount", df.drop("bronze_key", "copies", "has_money"))
        pairs = freeze(sql(self.s, "discrepancies"), "comparisons")
        self.flag(pairs, [("claim_disagrees", "CLAIM_TOTAL_DISAGREES"), ("lines_disagree", "LINE_TOTAL_DISAGREES")])

    def quality(self):
        issues = reduce(lambda a, b: a.unionByName(b), self.issues)
        issues = (issues.withColumn("snapshot_id", F.lit(self.sid))
                  .withColumn("entity_key", F.sha2(F.concat_ws("|", "bronze_key", "entity_path"), 256))
                  .withColumn("severity", F.when(F.col("disposition") == "REJECT", "ERROR")
                              .when(F.col("disposition") == "OUT_OF_SCOPE", "INFO").otherwise("WARNING")))
        issues = self.write("dq_issue", issues.dropDuplicates(["entity_key", "rule_code"]))
        rejects = (issues.where("disposition='REJECT'")
                   .groupBy("snapshot_id", "resource_type", "entity_key", "bronze_key", "entity_path")
                   .agg(F.array_sort(F.collect_set("rule_code")).alias("reason_codes"))
                   .withColumnRenamed("entity_key", "rejection_key")
                   .withColumn("batch_id", F.lit(self.run["batch_id"]))
                   .withColumn("source_system", F.lit(self.run["source_system"]))
                   .withColumn("raw_entry_json", F.lit(None).cast("string"))
                   .withColumn("rejected_at", F.current_timestamp()))
        self.write("dq_quarantine", rejects)

    def reconcile(self):
        results = {}
        roots = {"Patient": "silver_patient", EOB: "silver_claim", "Claim": "silver_claim_request",
                 "Encounter": "silver_encounter", "Coverage": "silver_coverage"}
        disposition = self.s.sql("""
            SELECT bronze_key,resource_type,disposition
            FROM dq_issue WHERE entity_path='$' AND disposition IN ('REJECT','OUT_OF_SCOPE')
            GROUP BY bronze_key,resource_type,disposition
        """)
        for kind, table in roots.items():
            before = self.current[kind].select("bronze_key")
            after = self.s.table(table)
            if kind == "Coverage":
                after = after.where("origin='STANDALONE'")
            accounted = after.select("bronze_key").unionByName(
                disposition.where(F.col("resource_type") == kind).select("bronze_key"))
            check = (before.withColumn("expected", F.lit(1)).unionByName(
                    accounted.withColumn("expected", F.lit(-1))).groupBy("bronze_key")
                    .agg(F.sum("expected").alias("balance"))
                    .agg(F.count("*"), F.count_if(F.col("balance") != 0)).first())
            require(check[1] == 0, kind + " disposition reconciliation failed")
            results[kind] = check[0]
        items = self.s.sql("""
          SELECT coalesce(sum(item_count),0) AS supplied FROM silver_claim
        """).first()[0]
        lost = self.s.sql("""
          SELECT count(*) FROM dq_quarantine WHERE entity_path LIKE '$.item[%]'
          AND size(split(entity_path,'[.]'))=2
        """).first()[0]
        require(items == self.tables["silver_claim_line"]["rows"] + lost, "Unbalanced line counts")
        results.update(items=items, rejected_items=lost)
        require(self.tables["silver_claim"]["rows"] and self.tables["silver_claim_line"]["rows"],
                "No usable claim activity. Assess another test source.")
        return results

    def build(self):
        self.load()
        self.entities()
        self.coverage()
        self.lines()
        self.money()
        self.quality()
        return self.reconcile()
