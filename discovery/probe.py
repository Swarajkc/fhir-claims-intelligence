"""Bounded, read-only requests for Phase 1. No checkpoint, source file or table writes."""
from datetime import datetime, timezone
from decimal import Decimal
from time import sleep
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://hapi.fhir.org/baseR4"
EOB = "ExplanationOfBenefit"
TYPES = ("Patient", EOB, "Claim", "Coverage", "Encounter")
LINKS = ["patient", "provider", "claim", "coverage", "encounter"]


class ProbeError(Exception):
    """Safe to print. Do not attach server payloads or paging tokens."""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def session():
    client = requests.Session()
    client.headers.update({"Accept": "application/fhir+json"})
    retries = Retry(total=2, backoff_factor=0.75, allowed_methods={"GET"},
                    status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False)
    client.mount("https://", HTTPAdapter(max_retries=retries))
    return client


def get_json(client, url, label, params=None):
    try:
        r = client.get(url, params=params, timeout=(8, 45), allow_redirects=False)
    except requests.RequestException as exc:
        raise ProbeError(f"{label} failed ({type(exc).__name__}). Check connectivity.") from None
    if r.status_code != 200:
        raise ProbeError(f"{label} returned HTTP {r.status_code}.")
    try:
        data = r.json(parse_float=Decimal)
    except ValueError:
        raise ProbeError(f"{label} returned invalid JSON.") from None
    if not isinstance(data, dict) or data.get("resourceType") == "OperationOutcome":
        raise ProbeError(f"{label} did not return the requested resource.")
    return data


def capabilities(client):
    doc = get_json(client, BASE + "/metadata", "metadata")
    if doc.get("resourceType") != "CapabilityStatement" or doc.get("fhirVersion") != "4.0.1":
        raise ProbeError("Expected an R4 4.0.1 CapabilityStatement. Review source version.")
    resources = {r["type"]: r for rest in doc["rest"] if rest["mode"] == "server"
                 for r in rest.get("resource", [])}
    result = {}
    for name in TYPES:
        resource = resources.get(name, {})
        modes = {v["code"] for v in resource.get("interaction", [])}
        if "search-type" not in modes:
            raise ProbeError(f"{name} search is not advertised.")
        result[name] = {
            "read": "read" in modes, "search": True,
            "last_updated_search": any(v["name"] == "_lastUpdated"
                                       for v in resource.get("searchParam", []))
        }
    includes = set(resources[EOB].get("searchInclude", []))
    if "*" not in includes and any(f"{EOB}:{k}" not in includes for k in LINKS):
        raise ProbeError("Required EOB reference includes are not advertised.")
    return {"base": BASE, "fhir_version": doc["fhirVersion"], "resources": result}


def search(client, url, label, params=None):
    bundle = get_json(client, url, label, params)
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset":
        raise ProbeError(f"{label} expected Bundle.type=searchset.")
    return bundle


def count(client, name):
    bundle = search(client, f"{BASE}/{name}", name + " count",
                    {"_summary": "count", "_total": "accurate"})
    number = bundle.get("total")
    if type(number) is not int or number < 0:
        raise ProbeError(f"{name} returned no usable Bundle.total. Volume is unknown.")
    if number == 0:
        raise ProbeError(f"{name} returned zero matches.")
    return number


def next_url(bundle, name):
    links = [item.get("url") for item in bundle.get("link", [])
             if item.get("relation") == "next"]
    if not links:
        return None
    if len(links) != 1 or not isinstance(links[0], str) or not links[0]:
        raise ProbeError(f"{name} has a malformed next link.")
    url = urljoin(f"{BASE}/{name}", links[0])
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc != "hapi.fhir.org" or parts.fragment
            or parts.path.rstrip("/") not in ("/baseR4", f"/baseR4/{name}")):
        raise ProbeError(f"{name} returned an out-of-scope next link.")
    return url


def inspect_resource(client, name, limits, pause, observer):
    """Report exact count response separately from the pages actually inspected."""
    expected = count(client, name)
    snapshot = {"count_utc": utc_now(), "reported": expected, "count_http": 200,
                "page_size": limits["page_size"], "page_rows": [], "included_entries": 0}
    params = {"_count": limits["page_size"]}
    if name == EOB:
        params["_include"] = [f"{EOB}:{link}" for link in LINKS]
    url = f"{BASE}/{name}"
    seen_pages = set()
    ids = set()
    null_ids = 0
    for page_no in range(1, limits["pages"] + 1):
        if url in seen_pages:
            raise ProbeError(f"{name} repeated a page URL.")
        seen_pages.add(url)
        sleep(pause)
        doc = search(client, url, f"{name} page {page_no}", params)
        params = None  # The server's next URL is opaque and already has its own query.
        rows = 0
        for entry in doc.get("entry", []):
            row = entry.get("resource", {})
            mode = entry.get("search", {}).get("mode", "match")
            if mode == "include" and name == EOB:
                observer.include(row)
                snapshot["included_entries"] += 1
            elif mode == "match" and row.get("resourceType") == name:
                rows += 1
                if row.get("id"):
                    ids.add(row["id"])
                else:
                    null_ids += 1
                observer.observe(name, row)
            else:
                raise ProbeError(f"{name} page {page_no} has an outcome or unexpected entry.")
        if not rows:
            raise ProbeError(f"{name} returned no matches on page {page_no}.")
        snapshot["page_rows"].append(rows)
        url = next_url(doc, name)
        if url is None:
            break
    n = sum(snapshot["page_rows"])
    snapshot.update(search_http=200, matched=n, distinct_ids=len(ids), missing_ids=null_ids,
                    repeated_ids=n - null_ids - len(ids), more_pages=url is not None,
                    last_page_utc=utc_now())
    return snapshot
