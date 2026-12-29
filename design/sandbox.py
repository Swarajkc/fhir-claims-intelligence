"""Validate proposed empty Delta tables and optional synthetic contract examples locally.

This command creates a private temporary warehouse, never a persistent metastore.
Use a fresh Python process. No HAPI connection, production configuration or raw data.
"""
import argparse
import os
from pathlib import Path
import sys
import tempfile

from contract import load, require, statement, validate


def build_spark(root, jars):
    if any(os.getenv(k) for k in ["DATABRICKS_RUNTIME_VERSION", "SPARK_REMOTE",
                                  "SPARK_CONNECT_MODE_ENABLED", "PYSPARK_GATEWAY_PORT"]):
        raise RuntimeError("Run this local-only test from a clean terminal outside an active cluster.")
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
    from pyspark.sql import SparkSession
    base = (SparkSession.builder.master("local[2]").appName("Phase2-contract-review")
            .config("spark.ui.enabled", "false")
            .config("spark.driver.bindAddress", "127.0.0.1")
            .config("spark.sql.shuffle.partitions", "2")
            .config("spark.sql.session.timeZone", "UTC")
            .config("spark.sql.catalogImplementation", "in-memory")
            .config("spark.sql.warehouse.dir", (root / "warehouse").as_uri())
            .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
            .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog"))
    if jars:
        deps = [jars / f"{n}-4.0.0.jar" for n in ("delta-spark_2.13", "delta-storage")]
        require(all(j.is_file() for j in deps), "Both matching Delta JARs must be present.")
        base = base.config("spark.jars", ",".join(j.as_uri() for j in deps))
    else:
        from delta import configure_spark_with_delta_pip
        base = configure_spark_with_delta_pip(base)
    return base.getOrCreate()


def validate_ddl(spark, root, tables):
    require(spark.sparkContext.master == "local[2]", "Refusing a non-local session")
    require(spark.conf.get("spark.sql.catalogImplementation") == "in-memory", "Refusing a persistent catalog")
    # Use only newly created test locations. Contract SQL is generated from validated types.
    for name, model in tables.items():
        path = root / "tables" / name
        require(not path.exists(), "Temporary path already exists")
        sql = statement(name, model).removesuffix(";")
        spark.sql(sql + " LOCATION '" + path.as_uri().replace("'", "%27") + "'")
        actual = spark.table(name).schema
        require(actual.fieldNames() == list(model["columns"]), name + " column order")
        for field in actual.fields:
            expected = model["columns"][field.name]
            require(field.dataType.simpleString().upper() == expected["type"].upper(), name + " type")
        require((path / "_delta_log").is_dir(), name + " missing transaction log")
        print("PASS  Delta DDL", name, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jars", type=Path, help="Optional directory with matching Delta 4.0.0 JVM jars.")
    parser.add_argument("--ddl-only", action="store_true", help="Test only the proposed schemas.")
    args = parser.parse_args()
    tables = load()
    validate(tables)
    jars = args.jars.resolve() if args.jars else None
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="fhir-architecture-") as name:
        root = Path(name).resolve()
        os.chdir(root)
        try:
            spark = build_spark(root, jars)
            try:
                spark.sparkContext.setLogLevel("ERROR")
                print("Spark", spark.version, "with temporary local Delta storage", flush=True)
                validate_ddl(spark, root, tables)
                if not args.ddl_only:
                    from scenarios import check_examples
                    check_examples(spark)
            finally:
                spark.stop()
        finally:
            os.chdir(cwd)
    print("PASS  Temporary warehouse removed. No pipeline or server was started.")


if __name__ == "__main__":
    main()
