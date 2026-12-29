"""Run the read-only discovery. Writes only aggregate findings and masked structures."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from decimal import DecimalException

from discovery.observations import Observations
from discovery.probe import (EOB, TYPES, ProbeError, capabilities, inspect_resource,
                             session, utc_now)

ROOT = Path(__file__).resolve().parent


def run(config):
    resources = config["resources"]
    if set(resources) != set(TYPES) or not 0.2 <= config["pause_seconds"] <= 10:
        raise ProbeError("Keep the five configured resources and a pause of 0.2 to 10 seconds.")
    for limits in resources.values():
        if not (1 <= limits["pages"] <= 30 and 1 <= limits["page_size"] <= 200
                and limits["pages"] * limits["page_size"] <= 3000):
            raise ProbeError("Use 1-30 pages, 1-200 rows per page, up to 3000 rows per type.")
    observer = Observations()
    out = {"started_utc": utc_now(), "inventory": {}}
    with session() as client:
        out["server"] = capabilities(client)
        print("HAPI /metadata  HTTP 200  FHIR", out["server"]["fhir_version"], flush=True)
        for name, limits in resources.items():
            result = inspect_resource(client, name, limits, config["pause_seconds"], observer)
            out["inventory"][name] = result
            print(f"{name:22s}  HTTP 200  matched={result['matched']}  "
                  f"reported={result['reported']}  pages={len(result['page_rows'])}  "
                  f"more={result['more_pages']}", flush=True)
    out.update(observer.finish())
    out["finished_utc"] = utc_now()
    if not out["details"]["lines"].get("count") or not out["financial"]["payment"].get("numeric"):
        raise ProbeError(f"{EOB} sample lacks line or payment evidence. Stop for review.")
    return out, observer.shapes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New directory only. Default runs/<UTC timestamp>.")
    args = parser.parse_args()
    path = args.out or ROOT / "runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if path.exists():
        parser.error("Output already exists. Choose a new directory.")
    try:
        config = json.loads((ROOT / "scope.json").read_text(encoding="utf-8"))
        results, examples = run(config)
        path.mkdir(parents=True, exist_ok=False)
        for filename, data in (("profile.json", results), ("structures.json", examples)):
            with (path / filename).open("x", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
                handle.write("\n")
        print(f"Review {path} and run python validate.py \"{path}\"")
    except ProbeError as exc:
        print(f"STOP. {exc} Retry the public server later. If persistent, review the synthetic "
              "alternatives in the source report before changing sources.", file=sys.stderr)
        return 2
    except (KeyError, TypeError, AttributeError, ValueError, OSError, DecimalException) as exc:
        print(f"STOP. {type(exc).__name__}. Check JSON shape, configuration and output path. "
              "Do not use an incomplete run.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
