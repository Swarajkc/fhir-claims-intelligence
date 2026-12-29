"""The boundary from validated Delta aggregates to a local read-only snapshot."""
from pyspark.sql import functions as F
from .store import PANELS, MAX_ROWS, create_store
from .common import DEMO, FHIR, require


def band(name):
    v = F.col(name)
    return (F.when(v == 0,"0").when(v == 1,"1").when(v <= 4,"2–4")
            .when(v <= 9,"5–9").otherwise("10+"))


def publish(spark, root, folder, run, manifest):
    from .checks import queries
    require(set(queries()) <= set(manifest["checks"]) and manifest["foreign_keys_checked"] == 13,
            "Incomplete release audit")
    require(run["source_system"] in (DEMO, FHIR), "Unapproved source")
    sid = manifest["snapshot_id"]
    clients = spark.table("gold_patient_utilization").where(F.col("snapshot_id") == sid)
    histogram = (clients.groupBy(band("active_eobs").alias("claims_band"),
                                  band("encounter_count").alias("visits_band"))
                 .agg(F.count("*").alias("patients")))
    meta = {k: manifest[k] for k in ("snapshot_id", "state", "as_of_utc", "checks", "rules_version",
                                     "map_version", "foreign_keys_checked", "reconciled")}
    meta["source"] = "demo" if run["source_system"] == DEMO else "hapi"
    counts = {"people":manifest["tables"]["gold_patient_utilization"]["rows"]}
    sources = {}
    for panel, (name, fields) in PANELS.items():
        if panel == "utilization":
            df = histogram
            counts[panel] = histogram.count()
        else:
            df = spark.table(name).where(F.col("snapshot_id") == sid)
            counts[panel] = manifest["tables"][name]["rows"]
        require(counts[panel] <= MAX_ROWS, "Local dashboard size exceeded. Assess a warehouse-backed release.")
        sources[panel] = df.select(*fields.split()).toLocalIterator()
    create_store(root / "serving", meta, sources, counts)
