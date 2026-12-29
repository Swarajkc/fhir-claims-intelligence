"""R4 resource projections and Spark expressions. No Python UDFs."""
from pyspark.sql import functions as F, Window
from .common import FHIR, EOB, TYPES, CONFIG

REF = "STRUCT<reference:STRING,identifier:STRUCT<system:STRING,value:STRING>,display:STRING>"
CODES = "ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>"
CC = f"STRUCT<coding:{CODES},text:STRING>"
MONEY = "STRUCT<value:STRING,currency:STRING>"
PERIOD = "STRUCT<start:STRING,end:STRING>"
AMOUNTS = f"ARRAY<STRUCT<category:{CC},amount:{MONEY},reason:{CC},value:STRING>>"
COVER = f"id:STRING,status:STRING,type:{CC},payor:ARRAY<{REF}>,beneficiary:{REF},period:{PERIOD}"
CLAIM = f"status:STRING,use:STRING,type:{CC},patient:{REF},created:STRING,provider:{REF}"
LINE = (f"sequence:INT,productOrService:{CC},category:{CC},quantity:STRUCT<value:STRING>,"
        f"net:{MONEY},servicedDate:STRING,servicedPeriod:{PERIOD},encounter:ARRAY<{REF}>,"
        f"adjudication:{AMOUNTS},detail:ARRAY<STRUCT<sequence:INT>>")
SHAPES = {
    "Patient": "active:BOOLEAN",
    "Claim": CLAIM + f",total:{MONEY}",
    "Coverage": COVER,
    "Encounter": f"subject:{REF},status:STRING,class:STRUCT<system:STRING,code:STRING>,"
                 f"period:{PERIOD},serviceProvider:{REF}",
    EOB: CLAIM + f",outcome:STRING,insurer:{REF},claim:{REF},billablePeriod:{PERIOD},"
         f"payment:STRUCT<amount:{MONEY},date:STRING>,total:{AMOUNTS},adjudication:{AMOUNTS},"
         f"identifier:ARRAY<STRUCT<system:STRING,value:STRING>>,item:ARRAY<STRUCT<{LINE}>>,"
         f"contained:ARRAY<STRUCT<resourceType:STRING,{COVER}>>,"
         f"insurance:ARRAY<STRUCT<focal:BOOLEAN,coverage:{REF}>>,addItem:ARRAY<STRUCT<itemSequence:ARRAY<INT>>>"
}
ID = "^[A-Za-z0-9.-]{1,64}$"
PROVIDERS = "Practitioner|PractitionerRole|Organization"


def problem(condition, code):
    return F.when(F.expr(condition) if isinstance(condition, str) else condition, F.lit(code))


def reasons(*rules):
    return F.array_compact(F.array(*[problem(test, code) for test, code in rules]))


def normalize(reference, target):
    """A literal local reference is a candidate. Joins separately verify the target and patient."""
    val = F.col(reference + ".reference")
    path = F.regexp_replace(val, r"^https://hapi\.fhir\.org/baseR4/", "")
    return F.when(path.rlike(f"^({target})/[A-Za-z0-9.-]{{1,64}}$"), path)


def state(reference, normalized):
    return (F.when(F.col(reference).isNull(), "MISSING")
            .when(normalized.isNotNull(), "LITERAL")
            .when(F.col(reference + ".reference").contains("/_history/"), "VERSION_UNVERIFIED")
            .when(F.col(reference + ".reference").isNotNull(), "UNSUPPORTED_REFERENCE")
            .when(F.col(reference + ".identifier").isNotNull(), "IDENTIFIER_ONLY")
            .when(F.col(reference + ".display").isNotNull(), "DISPLAY_ONLY")
            .otherwise("MISSING"))


def cal_day(col):
    return F.when(F.col(col).rlike(r"^\d{4}-\d{2}-\d{2}(T.*)?$"),
                  F.substring(col, 1, 10).try_cast("date"))


def month(text, day):
    return (F.when(day.isNotNull(), F.date_format(day, "yyyy-MM"))
            .when(F.col(text).rlike(r"^[0-9]{4}-(0[1-9]|1[012])$"), F.col(text))
            .otherwise(F.lit("UNKNOWN")))


def timestamp(col):
    return F.when(F.col(col).rlike(r"T.*(Z|[+-][0-9]{2}:[0-9]{2})$"), F.col(col).try_cast("timestamp"))


def invalid_date(col):
    val = F.col(col)
    return val.isNotNull() & ~(val.rlike(r"^[0-9]{4}(-(0[1-9]|1[012]))?$") |
                               (cal_day(col).isNotNull() & (~val.contains("T") | timestamp(col).isNotNull())))


def number(col):
    # Check scale before a cast. Scientific notation and fractions outside this policy go to review.
    return F.when(F.col(col).rlike(r"^-?[0-9]{1,18}([.][0-9]{1,16})?$"),
                  F.col(col).try_cast("decimal(34,16)"))


def valid_money(col):
    n = number(col + ".value")
    return F.when((n >= 0) & F.col(col + ".currency").isin(CONFIG["currencies"]), n)


def current(df, kind, sid):
    # Never rank opaque version IDs. Tied conflicting payloads must be resolved before acceptance.
    key = F.coalesce(F.col("resource_id"), F.col("bronze_key"))
    group = Window.partitionBy(key)
    order = group.orderBy(F.col("source_updated_at").desc_nulls_last(), F.col("bronze_key"))
    tie = Window.partitionBy(key, "source_updated_at")
    ranked = (df.withColumn("tied", F.count("*").over(tie) > 1)
              .withColumn("uncertain", (F.count("source_updated_at").over(group) != F.count("*").over(group))
                          & (F.count("*").over(group) > 1))
              .withColumn("rn", F.row_number().over(order)).filter("rn=1"))
    shape = "STRUCT<_corrupt_record:STRING," + SHAPES[kind] + ">"
    parsed = ranked.select("source_system", "resource_type", "resource_id", "bronze_key",
                           "batch_id", "source_updated_at", "search_mode", "tied", "uncertain",
                           F.lit(sid).alias("snapshot_id"),
                           F.concat_ws("|", "source_system", F.concat_ws("/", "resource_type",
                                                                         "resource_id")).alias("k"),
                           F.from_json("raw_json", shape).alias("r"))
    rules = [("resource_id is null", "MISSING_ID"),
             (~F.col("resource_id").rlike(ID), "INVALID_ID"),
             ("tied or uncertain", "AMBIGUOUS_VERSION"),
             ("search_mode <> 'match' or r is null or r._corrupt_record is not null", "INVALID_STRUCTURE")]
    if kind in ("Coverage", "Encounter", EOB, "Claim"):
        rules.append(("nullif(trim(r.status),'') is null", "MISSING_STATUS"))
    if kind in (EOB, "Claim"):
        rules.extend([("r.patient is null", "MISSING_PATIENT"),
                      ("r.use is null", "MISSING_USE"), ("r.type is null", "MISSING_TYPE"),
                      ("r.provider is null", "MISSING_PROVIDER"), ("r.created is null", "MISSING_CREATED"),
                      (invalid_date("r.created"), "INVALID_CREATED")])
    if kind == EOB:
        rules.extend([("r.insurer is null", "MISSING_INSURER"),
                      ("r.outcome is null", "MISSING_OUTCOME"),
                      ("r.status not in ('active','cancelled','draft','entered-in-error')", "INVALID_STATUS"),
                      ("r.outcome not in ('queued','complete','error','partial')", "INVALID_OUTCOME"),
                      ("r.use not in ('claim','preauthorization','predetermination')", "INVALID_USE"),
                      ("coalesce(size(r.insurance),0)=0", "MISSING_INSURANCE")])
    if kind == "Coverage":
        rules.extend([("r.beneficiary is null", "MISSING_BENEFICIARY"),
                      ("coalesce(size(r.payor),0)=0", "MISSING_PAYOR")])
    if kind == "Encounter":
        rules.append(("r.class is null", "MISSING_CLASS"))
    return parsed.withColumn("errors", reasons(*rules))


def with_patient(df, field, spark):
    token = normalize(field, "Patient")
    candidates = df.withColumn("token", token).withColumn("patient_state", state(field, token))
    patients = spark.table("silver_patient").select("patient_key")
    return (candidates.join(patients, F.concat("source_system", F.lit("|"), "token") ==
                            F.col("patient_key"), "left")
            .withColumn("patient_link", F.when(F.col("patient_key").isNotNull(), "RESOLVED")
                        .when(F.col("token").isNotNull(), "NOT_LOADED").otherwise(F.col("patient_state")))
            .drop("token", "patient_state"))
