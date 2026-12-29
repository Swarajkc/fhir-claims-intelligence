"""Phase 3. Five insert-only Delta tables and an atomic batch frontier."""
import logging
from pyspark.sql import functions as F, Window

from .common import TYPES, now, read, require, save
from .lake import delta, json_rows, schema, upsert_new

log = logging.getLogger("claims")


def merge_batch(spark, root, run):
    pending = root / "pending.json"
    source = root / "spool" / run["batch_id"]
    bronze = root / "bronze"
    require(set(run["counts"]) == set(TYPES), "Missing source windows")
    for kind, table in TYPES.items():
        if table in run["versions"]:
            continue
        path = source / (kind + ".jsonl")
        observations = (spark.read.schema(schema(table)).option("mode", "FAILFAST")
                        .json(path.resolve().as_uri()))
        counts = run["counts"][kind]
        audit = observations.agg(F.count("*"), F.countDistinct("bronze_key"),
                                 F.count_if(~F.sha2("raw_json", 256).eqNullSafe(F.col("raw_sha256")))).first()
        require(audit[0] == counts["entries_seen"] and audit[2] == 0, "Spool integrity mismatch")
        w = Window.partitionBy("bronze_key").orderBy("page_number", "entry_position")
        unique = observations.withColumn("ordinal", F.row_number().over(w)).filter("ordinal=1").drop("ordinal")
        version = upsert_new(unique, bronze, table)
        # Count committed keys for this run even if the JVM stopped after an earlier MERGE.
        stored = delta(spark, bronze, table, version)
        inserted = stored.where(F.col("batch_id") == run["batch_id"]).count()
        require(inserted <= audit[1] and unique.join(stored, "bronze_key", "left_anti").limit(1).count() == 0,
                "Bronze failed durable key reconciliation")
        if run["kind"] == "full":
            unseen = stored.where("resource_id is not null").select("resource_id").distinct().join(
                unique.select("resource_id"), "resource_id", "left_anti").limit(1).count()
            require(not unseen, kind + " full scan lost existing IDs. Inspect source reset or deletions.")
        run["stats"][kind] = dict(**counts, inserted_rows=inserted, replay_rows=audit[0] - inserted,
                                  rejected_entries=0, state="COMPLETE", error_code=None,
                                  batch_id=run["batch_id"], resource_type=kind,
                                  source_system=run["source_system"], window_start=run["start"],
                                  window_end=run["end"], run_kind=run["kind"],
                                  started_at=run["end"], completed_at=now())
        run["versions"][table] = version
        save(pending, run)
        log.info("%s · %s inserted · %s replayed", table, inserted, audit[0] - inserted)
    batch = json_rows(spark, "ops_batch", list(run["stats"].values()))
    run["versions"]["ops_batch"] = upsert_new(batch, bronze, "ops_batch")
    save(source / "committed.json", run)
    save(root / "bronze.json", run)
    pending.unlink(missing_ok=True)
    for kind in TYPES:
        (source / (kind + ".jsonl")).unlink(missing_ok=True)
    return run
