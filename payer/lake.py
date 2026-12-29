"""Local Delta IO. Business transformations run as Spark SQL over named views."""
import logging
import os
from pathlib import Path
import sys

from delta import DeltaTable, configure_spark_with_delta_pip
from pyspark.sql import SparkSession, functions as F

from .common import TABLES, require

logger = logging.getLogger("claims")


def spark_local(root, jars=None, threads=2):
    require(not any(os.getenv(k) for k in ("SPARK_REMOTE", "DATABRICKS_RUNTIME_VERSION",
                                          "SPARK_CONNECT_MODE_ENABLED", "PYSPARK_GATEWAY_PORT")),
            "Use a new local process outside a cluster")
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
    b = SparkSession.builder.master(f"local[{threads}]").appName("Claims intelligence")
    options = {
        "spark.sql.session.timeZone": "UTC", "spark.sql.ansi.enabled": "true",
        "spark.sql.catalogImplementation": "in-memory",
        "spark.sql.warehouse.dir": (root / "warehouse").as_uri(),
        "spark.sql.extensions": "io.delta.sql.DeltaSparkSessionExtension",
        "spark.sql.catalog.spark_catalog": "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        "spark.sql.shuffle.partitions": str(threads), "spark.default.parallelism": str(threads),
        "spark.databricks.delta.snapshotPartitions": "1", "spark.driver.memory": "3g",
        "spark.driver.bindAddress": "127.0.0.1", "spark.ui.enabled": "false",
        "spark.sql.debug.maxToStringFields": "8", "spark.sql.ui.retainedExecutions": "8",
        "spark.ui.retainedJobs": "8", "spark.ui.retainedStages": "16",
        "spark.driver.extraJavaOptions": "-XX:ActiveProcessorCount=4 -Xss2m",
    }
    for k, v in options.items():
        b = b.config(k, v)
    if jars:
        paths = [Path(jars).resolve() / (n + "-4.0.0.jar") for n in ("delta-spark_2.13", "delta-storage")]
        require(all(p.is_file() for p in paths), "Missing Delta 4.0.0 JVM dependencies")
        b = b.config("spark.jars", ",".join(p.as_uri() for p in paths))
    else:
        b = configure_spark_with_delta_pip(b)
    spark = b.getOrCreate()
    require(spark.sparkContext.master.startswith("local["), "Refusing nonlocal Spark")
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def schema(name):
    return ", ".join(f"\u0060{k}\u0060 {v['type']}" for k, v in TABLES[name]["columns"].items())


def typed(df, name):
    cols = TABLES[name]["columns"]
    require(set(cols) == set(df.columns) and len(cols) == len(df.columns),
            f"{name} shape mismatch {set(df.columns) ^ set(cols)}")
    # Keep nested struct-field case as declared in the approved data dictionary.
    return df.select(*[F.col(k).cast(v["type"]).alias(k) for k, v in cols.items()])


def json_rows(spark, name, rows):
    import json
    raw = [(json.dumps(r),) for r in rows]
    return spark.createDataFrame(raw, "row string").select(
        F.from_json("row", schema(name), {"mode": "FAILFAST"}).alias("r")).select("r.*")


def path_of(folder, name):
    require(name in TABLES, "Unknown table")
    return (folder / name).resolve().as_uri()


def delta(spark, folder, name, version=None):
    reader = spark.read.format("delta")
    if version is not None:
        reader = reader.option("versionAsOf", int(version))
    return reader.load(path_of(folder, name))


def upsert_new(df, folder, name):
    """Insert without changing previously committed source records, including on retry."""
    spark = df.sparkSession
    uri = path_of(folder, name)
    if not DeltaTable.isDeltaTable(spark, uri):
        df.write.format("delta").mode("errorifexists").save(uri)
    else:
        match = " AND ".join(f"dst.{k}=src.{k}" for k in TABLES[name]["key"])
        (DeltaTable.forPath(spark, uri).alias("dst").merge(df.alias("src"), match)
         .whenNotMatchedInsertAll().execute())
    return DeltaTable.forPath(spark, uri).history(1).select("version").first()[0]


def persist(df, folder, name, manifest, check=True):
    """Write only within a private candidate. Published snapshots are never passed here."""
    out = typed(df, name)
    uri = path_of(folder, name)
    out.write.format("delta").mode("overwrite").save(uri)
    spark = df.sparkSession
    stored = delta(spark, folder, name)
    stored.createOrReplaceTempView(name)
    if check:
        spec = TABLES[name]
        missing = " OR ".join(f"{c} IS NULL" for c, f in spec["columns"].items() if not f["nullable"])
        row = stored.agg(F.count("*"), F.countDistinct(*spec["key"]),
                         F.count_if(F.expr(missing))).first()
        require(row[0] == row[1] and row[2] == 0, name + " duplicate keys or missing required values")
        total = row[0]
    else:
        total = stored.count()
    manifest[name] = {"rows": total, "version": DeltaTable.forPath(spark, uri).history(1).first().version}
    logger.info("%s · %d rows", name, total)
    return stored
