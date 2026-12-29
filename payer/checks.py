"""Publication constraints compiled from the reviewed model and parameterized SQL."""
from functools import reduce
import re
from pyspark.sql import functions as F
from .common import HOME, TABLES, require


def check_links(spark):
    """Every populated cross-table key must reference one existing parent in this release."""
    violations = []
    for child, model in TABLES.items():
        for link in model["links"]:
            columns = link["local"]
            df = spark.table(child)
            if link["rule"] == "when_line":
                df = df.where("amount_scope='LINE'")
            elif link["rule"] != "required":
                df = df.where(F.col(columns[-1]).isNotNull())
            target = spark.table(link["parent"]).select(
                *[F.col(b).alias(a) for a,b in zip(columns, link["columns"])])
            broken = df.join(target, columns, "left_anti")
            violations.append(broken.limit(1).select(F.lit(child + "." + columns[-1]).alias("entity")))
    failures = reduce(lambda l,r: l.unionByName(r), violations).take(1)
    require(not failures, "Orphaned relationship " + (failures[0][0] if failures else ""))
    return len(violations)


def queries():
    text = (HOME / "design/sql/checks.sql").read_text(encoding="utf8")
    parts = re.split(r"^-- check: (\w+)\s*$", text, flags=re.M)
    return {k: s.strip().rstrip(";") for k,s in zip(parts[1::2], parts[2::2])}


def validate_sql(spark, sid):
    results = {}
    for name, query in queries().items():
        n = spark.sql(query, args={"snapshot_id": sid}).limit(1).count()
        require(n == 0, name + " failed reconciliation")
        results[name] = n
    require(len(results) == 13, "Missing validation SQL")
    return results
