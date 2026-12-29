"""Run the supplied SQL evidence checks with no network or persistent database."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent


def checks(profile):
    sql = (ROOT / "validation.sql").read_text(encoding="utf-8")
    connection = sqlite3.connect(":memory:")
    try:
        return list(connection.execute(sql, {"doc": json.dumps(profile)}))
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ROOT / "evidence")
    args = parser.parse_args()
    try:
        report = json.loads((args.directory / "profile.json").read_text(encoding="utf-8"))
        samples = json.loads((args.directory / "structures.json").read_text(encoding="utf-8"))
        rows = checks(report)
        rows.append(("Structures / five required resources", len(
            set(samples) & {"Patient", "ExplanationOfBenefit", "Claim", "Coverage", "Encounter"}), 5))
        for kind in ("ExplanationOfBenefit", "Claim", "Coverage"):
            rows.append((kind + " / requested full scan", report["inventory"][kind]["more_pages"], False))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        print("Check the input directory and SQLite version (3.38+).", type(exc).__name__, file=sys.stderr)
        return 2
    failed = 0
    for test, actual, expected in rows:
        passed = actual is not None and actual == expected
        failed += int(not passed)
        print(f"{'PASS' if passed else 'REVIEW':6s} {test}  observed={actual} expected={expected}")
    print(f"{len(rows) - failed}/{len(rows)} checks passed. These check the profile, not FHIR conformance.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
