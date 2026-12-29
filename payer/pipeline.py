"""Build immutable candidate snapshots. A failed candidate cannot advance the website."""
import logging
from pathlib import Path
from .common import CONFIG, HOME, now, save, read, require, digest
from .lake import delta
from .silver import Silver

log = logging.getLogger("claims")


def identity(run):
    """Version the input and all code/configuration that affects a release."""
    paths = [HOME / "config/pipeline.json", HOME / "config/services.csv",
             HOME / "design/model.json", HOME / "design/sql/checks.sql"]
    paths += [HOME / "payer" / n for n in ("parse.py", "silver.py", "gold.py", "checks.py", "lake.py", "publish.py", "store.py")] + sorted((HOME / "payer/sql").glob("*.sql"))
    return digest(run["batch_id"], dict(sorted(run["versions"].items())), [p.read_text(encoding="utf8") for p in paths])[:24]


def build(spark, root, run, through):
    sid = identity(run)
    folder = root / "snapshots" / sid
    folder.mkdir(exist_ok=True, parents=True)
    stamp = folder / "snapshot.json"
    manifest = read(stamp)
    if manifest is None:
        manifest = dict(snapshot_id=sid, batch_id=run["batch_id"], source_system=run["source_system"],
                        as_of_utc=run["end"], map_version=CONFIG["map_version"],
                        rules_version=CONFIG["rules_version"], bronze=run["versions"],
                        tables={}, state="STARTED")
        manifest["reconciled"] = Silver(spark, root, folder, run, manifest).build()
        manifest["state"] = "SILVER"
        save(stamp, manifest)
    else:
        require(manifest["batch_id"] == run["batch_id"] and manifest["bronze"] == run["versions"],
                "Snapshot does not match input versions")
        for name, info in manifest["tables"].items():
            delta(spark, folder, name, info["version"]).createOrReplaceTempView(name)
    print("PASS  Silver", sid, manifest["reconciled"], flush=True)
    if through == "silver":
        return manifest
    from .gold import gold
    if manifest["state"] == "SILVER":
        gold(spark, root, folder, run, manifest)
        manifest["state"] = "VALIDATED"
        save(stamp, manifest)
    print("PASS  Gold", sid, manifest["checks"], flush=True)
    if through == "publish":
        from .publish import publish
        publish(spark, root, folder, run, manifest)
        print("PASS  Published", sid, flush=True)
    return manifest
