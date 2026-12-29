"""Read FHIR search bundles. Keep the exact UTF-8 JSON of every resource."""
from datetime import datetime
from email.utils import parsedate_to_datetime
import hashlib
import json
import logging
import re
import time
from urllib.parse import urljoin, urlsplit

import requests

from .common import CONFIG, FHIR, TYPES, digest, now, require

log = logging.getLogger("claims")
DECODER = json.JSONDecoder()
SPACE = re.compile(r"[ \n\r\t]*")


def members(text, array=False):
    """Walk a previously validated JSON container, retaining exact value substrings."""
    pos = SPACE.match(text, 1).end()
    end = "]" if array else "}"
    seen = set()
    while text[pos] != end:
        key = None
        if not array:
            key, pos = DECODER.raw_decode(text, pos)
            require(key not in seen, "Ambiguous duplicate Bundle key")
            seen.add(key)
            pos = SPACE.match(text, SPACE.match(text, pos).end() + 1).end()
        _, stop = DECODER.raw_decode(text, pos)
        yield key, text[pos:stop]
        pos = SPACE.match(text, stop).end()
        if text[pos] == ",":
            pos = SPACE.match(text, pos + 1).end()


def parse_page(body):
    text = body.decode("utf-8-sig").strip()
    doc = json.loads(text)
    require(isinstance(doc, dict) and doc.get("resourceType") == "Bundle"
            and doc.get("type") == "searchset", "Expected an R4 searchset Bundle")
    require(isinstance(doc.get("entry", []), list), "Invalid entry array")
    raw = dict(members(text)).get("entry", "[]")
    for entry, (_, chunk) in zip(doc.get("entry", []), members(raw, True), strict=True):
        if not isinstance(entry, dict):
            yield None, chunk
            continue
        mode = (entry.get("search") or {}).get("mode", "match")
        require(mode == "match", "Unexpected include or OperationOutcome on a direct search")
        value = dict(members(chunk)).get("resource")
        yield (entry["resource"], value) if value else (None, chunk)


def safe_next(doc, name):
    links = [l.get("url") for l in doc.get("link", []) if l.get("relation") == "next"]
    if not links:
        return None
    require(len(links) == 1 and isinstance(links[0], str) and links[0], "Invalid next link")
    url = urljoin(FHIR + "/" + name, links[0])
    p = urlsplit(url)
    require(p.scheme == "https" and p.netloc == urlsplit(FHIR).netloc and not p.fragment
            and p.path.rstrip("/") in ("/baseR4", "/baseR4/" + name), "Unsafe next link")
    return url


def instant(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value)
        if "T" in value and dt.tzinfo:
            return dt
    except ValueError:
        pass
    return None


class Hapi:
    def __init__(self, session=None):
        self.http = session or requests.Session()
        self.http.headers.update({"Accept": "application/fhir+json"})

    def get(self, url, params=None):
        status = "network"
        for attempt in range(CONFIG["attempts"]):
            delay = 2 ** attempt
            try:
                r = self.http.get(url, params=params, timeout=(10, CONFIG["timeout_seconds"]),
                                  allow_redirects=False)
                status = r.status_code
                if status == 200:
                    return r.content
                if status not in (408, 429, 500, 502, 503, 504):
                    break
                retry = r.headers.get("Retry-After")
                if retry:
                    try:
                        delay = max(delay, int(retry) if retry.isdigit()
                                    else parsedate_to_datetime(retry).timestamp() - time.time())
                    except (TypeError, ValueError, OverflowError):
                        pass
            except requests.RequestException:
                status = "network"
            if attempt + 1 < CONFIG["attempts"]:
                require(delay <= 120, "Long Retry-After. Resume this batch later.")
                log.warning("Retry %d after %s", attempt + 1, status)
                time.sleep(delay)
        raise RuntimeError(f"HAPI request failed ({status}). No release. Retry or assess CMS Blue Button synthetic data.")

    def check(self):
        meta = json.loads(self.get(FHIR + "/metadata"))
        require(meta.get("resourceType") == "CapabilityStatement" and meta.get("fhirVersion") == "4.0.1",
                "Expected HAPI R4 4.0.1")
        available = {r["type"]: r for s in meta["rest"] if s.get("mode") == "server"
                     for r in s.get("resource", [])}
        for kind in TYPES:
            r = available.get(kind, {})
            require(any(x["code"] == "search-type" for x in r.get("interaction", []))
                    and any(x["name"] == "_lastUpdated" for x in r.get("searchParam", [])),
                    kind + " missing required search capabilities")

    def pages(self, name, start, end):
        require(name in TYPES, "Unknown endpoint")
        url = FHIR + "/" + name
        params = [("_count", CONFIG["page_size"]), ("_total", "accurate"),
                  ("_lastUpdated", "ge" + start), ("_lastUpdated", "lt" + end)]
        seen = set()
        while url:
            require(url not in seen and len(seen) < CONFIG["maximum_pages"], "Pagination loop or limit")
            seen.add(url)
            time.sleep(CONFIG["pause_seconds"])
            body = self.get(url, params)
            doc = json.loads(body)
            require(doc.get("resourceType") == "Bundle" and doc.get("type") == "searchset",
                    "Search did not return a Bundle")
            url = safe_next(doc, name)
            params = None
            yield body, doc.get("total")


def original(name, raw, resource, run, page, pos, stamp):
    kind_ok = isinstance(resource, dict) and resource.get("resourceType") == name
    rid = resource.get("id") if kind_ok else None
    rid = rid if isinstance(rid, str) and rid else None
    meta = resource.get("meta") if kind_ok else None
    if not isinstance(meta, dict):
        meta = {}
    ver = meta.get("versionId")
    ver = ver if isinstance(ver, str) else None
    ts = instant(meta.get("lastUpdated"))
    if ts and run["source_system"] == FHIR:
        require(instant(run["start"]) <= ts < instant(run["end"]), "Server ignored update bounds")
    h = hashlib.sha256(raw.encode("utf8")).hexdigest()
    return dict(bronze_key=digest(run["source_system"], name, rid, ver, h),
                resource_id=rid, resource_type=name, raw_json=raw,
                raw_sha256=h, source_version=ver, source_updated_at=ts.isoformat() if ts else None,
                source_system=run["source_system"], batch_id=run["batch_id"], page_number=page,
                entry_position=pos, extraction_timestamp=stamp, ingestion_date=stamp[:10],
                search_mode="match" if kind_ok else "malformed")


def stage_one(client, name, run, directory):
    """A failed type restarts its fixed time window. Its partial file is never committed."""
    total = None
    n = missing = page = 0
    identities = set()
    temp = directory / (name + ".partial")
    with temp.open("w", encoding="utf8") as out:
        for page, (body, count) in enumerate(client.pages(name, run["start"], run["end"]), 1):
            if count is not None:
                require(type(count) is int and count >= 0 and total in (None, count),
                        name + " reported an inconsistent count")
                total = count
            stamp = now()
            for pos, (resource, raw) in enumerate(parse_page(body)):
                row = original(name, raw, resource, run, page, pos, stamp)
                if row["resource_id"]:
                    identities.add((row["resource_id"], row["source_version"] or row["raw_sha256"]))
                else:
                    missing += 1
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
            if page == 1 or page % 10 == 0:
                log.info("%s page %s, %d entries", name, page, n)
    require(page and total == n, name + " count mismatch or missing accurate total")
    require(n or run["kind"] == "incremental", name + " empty baseline. Assess another test source.")
    temp.replace(directory / (name + ".jsonl"))
    return dict(page_count=page, entries_seen=n, reported_total=total,
                distinct_identified_versions=len(identities), missing_id_entries=missing,
                repeated_version_entries=n - len(identities) - missing)
