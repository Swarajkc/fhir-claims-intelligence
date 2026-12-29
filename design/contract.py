"""Read the design contract, check its internal references and render review files."""
from pathlib import Path
import argparse
import json
import re

HOME = Path(__file__).resolve().parent
MODEL = HOME / "model.json"
REQUIRED = {
    "bronze": {"patient", "claim", "coverage", "encounter", "eob"},
    "silver": {"patient", "claim", "coverage", "encounter", "claim_line", "claim_request",
               "claim_coverage", "line_encounter", "amount"},
    "gold": {"claims_summary", "monthly_expenditure", "service_category",
             "patient_utilization", "provider_analytics", "claims_data_quality"},
}
FORBIDDEN = {"patient_key", "provider_ref", "resource_id", "eob_key", "bronze_key",
             "raw_json", "source_path", "identifier_group", "encounter_key"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load():
    def unique(items):
        result = dict(items)
        require(len(items) == len(result), "Duplicate JSON field")
        return result
    return json.loads(MODEL.read_text(encoding="utf-8"), object_pairs_hook=unique)["tables"]


def validate(tables):
    for layer, children in REQUIRED.items():
        require({layer + "_" + t for t in children} <= tables.keys(), f"Missing {layer} table")
    identifier = re.compile("[a-z][a-z0-9_]*")
    allowed = {"STRING", "TIMESTAMP", "DATE", "INT", "BIGINT", "BOOLEAN", "DECIMAL(34,16)",
               "DECIMAL(38,16)", "DECIMAL(20,10)", "ARRAY<STRING>",
               "ARRAY<STRUCT<system:STRING,code:STRING,version:STRING>>"}
    for name, table in tables.items():
        cols, key = table["columns"], table["key"]
        require(all(identifier.fullmatch(n) for n in [name, *cols]), name + " name")
        require(key and len(set(key)) == len(key) and set(key) <= cols.keys(), name + " key")
        require(all(not cols[k]["nullable"] for k in key), name + " nullable key")
        require(all(f["type"] in allowed and type(f["nullable"]) is bool
                    for f in cols.values()), name + " unsupported type")
        if name.startswith("bronze_"):
            require(cols == tables["bronze_eob"]["columns"], name + " bronze inconsistency")
        if name.startswith(("silver_", "gold_")):
            require("snapshot_id" in key, name + " snapshot missing")
        if name.startswith("gold_"):
            if name == "gold_patient_utilization":
                require(table["serve"] == "distribution_only", "Patient-grain data must stay private")
            else:
                require(table["serve"] == "aggregate" and not FORBIDDEN.intersection(cols),
                        name + " unsafe export")
        else:
            require(table["serve"] == "restricted", name + " cannot be published")
        for link in table["links"]:
            parent = tables[link["parent"]]
            require(link["columns"] == parent["key"], name + " incomplete parent key")
            require(len(link["local"]) == len(link["columns"]), name + " partial link")
            for a, b in zip(link["local"], link["columns"]):
                require(cols[a]["type"] == parent["columns"][b]["type"], name + " incompatible type")
                if link["rule"] == "required":
                    require(not cols[a]["nullable"], name + " nullable mandatory FK")
    return len(tables)


def statement(name, table):
    cols = [f"  `{n}` {f['type']}" + ("" if f["nullable"] else " NOT NULL")
            for n, f in table["columns"].items()]
    return f"CREATE TABLE `{name}` (\n" + ",\n".join(cols) + "\n) USING DELTA;"


def deliverables(tables):
    ddl = ["-- REVIEW ONLY. Unqualified names belong in a new isolated namespace.",
           "-- Logical keys and cross-table checks are documented in dictionary.md."]
    md = ["# Table contracts", "", "This proposed dictionary is generated from [model.json](model.json). "
          "Each primary key is a logical uniqueness rule. Relationships use the same snapshot. "
          "The local API receives only approved aggregate projections. All other records stay private.", ""]
    for name, table in tables.items():
        pk = ", ".join(table["key"])
        ddl.extend(["", "-- " + table["grain"], "-- Logical key (" + pk + ")", statement(name, table)])
        md.extend(["## " + name, "", table["grain"], "", f"**Logical key** &nbsp; `{pk}`",
                   "", f"**Access** &nbsp; `{table['serve']}`", ""])
        for link in table["links"]:
            md.extend(["`" + ", ".join(link["local"]) + "` → `" + link["parent"] +
                       "(" + ", ".join(link["columns"]) + ")` &nbsp; " + link["rule"], ""])
        md.extend(["| Column | Spark SQL type | Required |", "|---|---|---|"])
        for n, f in table["columns"].items():
            md.append(f"| `{n}` | `{f['type']}` | {'No' if f['nullable'] else 'Yes'} |")
        md.append("")
    return {"sql/proposed_delta.sql": "\n".join(ddl) + "\n", "dictionary.md": "\n".join(md)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Write review copies into a NEW directory only.")
    args = parser.parse_args()
    tables = load()
    validate(tables)
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
    for name, content in deliverables(tables).items():
        if args.export:
            path = args.export / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(content, encoding="utf-8")
        else:
            require((HOME / name).read_text(encoding="utf-8") == content, "Stale contract file " + name)
    print(f"PASS  {len(tables)} table contracts, {sum(len(t['links']) for t in tables.values())} "
          "key relationships and two review documents checked.")


if __name__ == "__main__":
    main()
