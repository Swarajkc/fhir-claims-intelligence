"""Aggregate-only SQLite contract shared by the publisher, API and portable viewer."""
from contextlib import closing, contextmanager
from decimal import Decimal
import json
import hashlib
import hmac
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from .common import HOME, read, save, require, now

# Explicit projection. Extra lakehouse columns can never reach SQLite automatically.
PANELS = {
    "claims": ("gold_claims_summary", "billing_month status outcome claim_type eob_count finance_scope_count"),
    "financials": ("gold_monthly_expenditure", "billing_month metric_code currency total_value observed_eobs zero_eobs dated_payments"),
    "services": ("gold_service_category", "service_month service_group line_count distinct_eobs"),
    "providers": ("gold_provider_analytics", "billing_month provider_type provider_alias active_eobs"),
    "utilization": ("utilization_bands", "claims_band visits_band patients"),
    "quality": ("gold_claims_data_quality", "rule_code population affected denominator rate severity"),
}
INTS = set("eob_count finance_scope_count observed_eobs zero_eobs dated_payments line_count distinct_eobs active_eobs patients affected denominator".split())
MAX_ROWS = 50000


class Unavailable(Exception):
    pass


class Expired(Exception):
    pass


def file_digest(path):
    if path.is_symlink() or path.stat().st_size > 64 * 1024 * 1024:
        raise Unavailable()
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_db(db, expected):
    require(db.execute("PRAGMA quick_check").fetchone()[0] == "ok", "Invalid export")
    for panel, (_, fields) in PANELS.items():
        names = [r[1] for r in db.execute(f"PRAGMA table_info({panel})")]
        require(names == fields.split(), "Unexpected web columns")
        length = db.execute(f"SELECT count(*) FROM {panel}").fetchone()[0]
        require(length == expected[panel] and length <= MAX_ROWS, "Serving counts failed")
    a = db.execute("SELECT coalesce(sum(eob_count),0) FROM claims WHERE status='active'").fetchone()[0]
    b = db.execute("SELECT coalesce(sum(active_eobs),0) FROM providers").fetchone()[0]
    n = db.execute("SELECT coalesce(sum(patients),0) FROM utilization").fetchone()[0]
    require(a == b and n == expected["people"], "Serving totals failed")
    require(db.execute("SELECT count(*) FROM quality WHERE affected>denominator OR affected<0").fetchone()[0] == 0,
            "Invalid quality count")


def create_store(serve, meta, sources, counts):
    """Build from iterators. Readers use the old pointer until all checks succeed."""
    sid = meta["snapshot_id"]
    require(re.fullmatch("[0-9a-f]{24}", sid), "Invalid release identifier")
    require(meta["state"] == "VALIDATED" and meta["checks"] and not any(meta["checks"].values()),
            "Only validated snapshots may be served")
    serve.mkdir(exist_ok=True, parents=True)
    tmp = serve / (uuid4().hex + ".tmp")
    out = serve / (sid + ".sqlite")
    try:
        with closing(sqlite3.connect(tmp)) as db, db:
            db.execute("CREATE TABLE metadata (body TEXT NOT NULL)")
            db.execute("INSERT INTO metadata VALUES (?)", (json.dumps(meta),))
            for name, (_, fields) in PANELS.items():
                columns = fields.split()
                defs = ",".join(k + (" INTEGER" if k in INTS else " TEXT") for k in columns)
                db.execute(f"CREATE TABLE {name} ({defs})")
                args = ",".join("?" for _ in columns)
                db.executemany(f"INSERT INTO {name} VALUES ({args})",
                               (tuple(format(v, "f") if isinstance(v, Decimal) else v for v in row)
                                for row in sources[name]))
                db.execute(f"CREATE INDEX i_{name} ON {name} ({columns[0]}, {columns[1]})")
            check_db(db, counts)
        if out.is_symlink():
            raise Unavailable()
        if not out.exists():
            tmp.replace(out)
        else:
            with closing(sqlite3.connect(out.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                check_db(db, counts)
                require(json.loads(db.execute("SELECT body FROM metadata").fetchone()[0]) == meta,
                        "Existing release metadata mismatch")
        save(serve / "current.json", {"snapshot_id":sid, "sha256":file_digest(out)})
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def opened(base, source, pin=None, samples=HOME / "samples"):
    if source not in ("demo", "hapi"):
        raise Unavailable()
    path = base / source / "serving"
    packaged = not (path / "current.json").exists() and samples is not None
    if packaged:
        path = samples / source / "serving"
    try:
        pointer = path / "current.json"
        if any(x.is_symlink() for x in (path.parent, path, pointer)):
            raise Unavailable()
        record = read(pointer, {})
        sid = record.get("snapshot_id", "")
        if not re.fullmatch("[0-9a-f]{24}", sid):
            raise Unavailable()
        if pin and pin != sid:
            raise Expired()
        selected = path / (sid + ".sqlite")
        if not hmac.compare_digest(file_digest(selected), record.get("sha256", "")):
            raise Unavailable()
        url = selected.resolve().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(url, uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.row_factory = sqlite3.Row
            meta = json.loads(db.execute("SELECT body FROM metadata").fetchone()[0])
            if meta["source"] != source or meta["snapshot_id"] != sid or meta["state"] != "VALIDATED":
                raise Unavailable()
            if not meta.get("checks") or any(meta["checks"].values()) or meta.get("foreign_keys_checked") != 13:
                raise Unavailable()
            yield db, {**meta, "packaged": packaged}
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError) as e:
        raise Unavailable() from e


def rows(db, name, filters=None, start=None, end=None, limit=MAX_ROWS, offset=0):
    fields = PANELS[name][1].split()
    conditions, params = [], []
    for k,v in (filters or {}).items():
        require(k in fields, "Unsupported filter")
        if v is not None:
            conditions.append(k+"=?")
            params.append(v)
    col = "service_month" if name == "services" else "billing_month"
    if start or end:
        require(col in fields, "No month dimension")
        conditions.append(col + " BETWEEN ? AND ?")
        params.extend([start or "0001-01", end or "9999-12"])
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    order = ("active_eobs DESC," if name == "providers" else "") + ",".join(fields)
    query = f"SELECT {','.join(fields)} FROM {name}{where} ORDER BY {order} LIMIT ? OFFSET ?"
    return [dict(row) for row in db.execute(query, [*params, limit, offset])]


def bundle(base, source, pin=None):
    with opened(base, source, pin) as (db, meta):
        return {"meta":meta, **{name:rows(db, name) for name in PANELS}}
