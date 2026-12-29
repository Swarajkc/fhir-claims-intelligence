"""Bounded FHIR extraction and recovery, independent of JVM startup."""
from datetime import datetime, timedelta
import logging
from uuid import uuid4

from .common import CONFIG, DEMO, FHIR, TYPES, now, read, require, save
from .fhir import Hapi, stage_one

BASELINE = "1900-01-01T00:00:00Z"
log = logging.getLogger("claims")


def extract(root, source="hapi", mode="auto", revision=1, client=None):
    system = DEMO if source == "demo" else FHIR
    head = read(root / "bronze.json")
    require(not head or head["source_system"] == system, "Use one directory per source")
    pending = root / "pending.json"
    run = read(pending)
    if not run:
        kind = ("incremental" if head else "full") if mode == "auto" else mode
        require(head or kind == "full", "A full baseline must complete first")
        start = BASELINE
        if kind == "incremental":
            start = (datetime.fromisoformat(head["end"]) - timedelta(
                seconds=CONFIG["overlap_seconds"])).isoformat().replace("+00:00", "Z")
        run = dict(source_system=system, start=start, end=now(), batch_id=uuid4().hex,
                   kind=kind, revision=revision, counts={}, versions={}, stats={})
        if head:
            require(run["end"] > head["end"], "Clock did not advance")
            if system == DEMO:
                require(revision >= head["revision"], "Demo revision cannot go backwards")
        save(pending, run)
    require(run["source_system"] == system and (source != "demo" or run["revision"] == revision),
            "Resume the pending source and revision first")
    folder = root / "spool" / run["batch_id"]
    folder.mkdir(parents=True, exist_ok=True)
    if client is None:
        if system == DEMO:
            from .synthetic import Synthetic
            client = Synthetic(run["revision"], (head or {}).get("revision", 0))
        else:
            client = Hapi()
    try:
        if len(run["counts"]) < len(TYPES):
            client.check()
        for name in TYPES:
            if name not in run["counts"]:
                run["counts"][name] = stage_one(client, name, run, folder)
                save(pending, run)
                log.info("Staged %s %s", name, run["counts"][name])
    except Exception as exc:
        save(folder / "failure.json", dict(when=now(), error=type(exc).__name__,
                                            complete=list(run["counts"])))
        raise
    return run
