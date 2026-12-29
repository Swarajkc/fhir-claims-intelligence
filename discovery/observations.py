"""Small, bounded aggregates for discovery. No row-level data in the output."""
from collections import Counter, defaultdict
from datetime import date

from .finance import Finances, amount, currency
from .overlap import overlap
from .probe import EOB
from .structure import keys, label, literal, ref_kind, shape

REQUIRED = ("status", "type", "use", "patient", "created", "insurer",
            "provider", "outcome", "insurance")
SERVICES = {
    "http://snomed.info/sct": "SNOMED_CT", "http://hl7.org/fhir/sid/cvx": "CVX",
    "http://hl7.org/fhir/sid/ndc": "NDC", "http://www.ama-assn.org/go/cpt": "CPT",
    "http://loinc.org": "LOINC", "http://www.nlm.nih.gov/research/umls/rxnorm": "RxNorm",
    "https://www.cms.gov/Medicare/Coding/HCPCSReleaseCodeSets": "HCPCS",
    "http://www.ada.org/cdt": "CDT",
    "http://terminology.hl7.org/CodeSystem/data-absent-reason": "absent_reason"
}
PATIENT_LINK = {"Claim": "patient", "Coverage": "beneficiary", "Encounter": "subject"}


def identifiers(row):
    return tuple(sorted({(i["system"], i["value"]) for i in row.get("identifier", [])
                         if i.get("system") and i.get("value")}))


def date_month(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10]).strftime("%Y-%m")
    except (TypeError, ValueError):
        return None  # Partial dates are not assigned invented days.


def links(row):
    for field in ("patient", "provider", "claim", "insurer"):
        yield field, row.get(field, {})
    for i in row.get("insurance", []):
        yield "coverage", i.get("coverage", {})
    for item in row.get("item", []):
        for enc in item.get("encounter", []):
            yield "encounter", enc
    for team in row.get("careTeam", []):
        yield "careTeam", team.get("provider", {})


class Observations:
    def __init__(self):
        self.shapes = {}
        self.fields = defaultdict(Counter)
        self.details = defaultdict(Counter)
        self.eobs = []
        self.included = {}  # Target key -> (direct patient key, Claim.total)
        self.direct = defaultdict(Counter)
        self.refs = defaultdict(Counter)
        self.months = defaultdict(set)
        self.id_sets = Counter()
        self.finance = Finances()

    def include(self, row):
        kind = row["resourceType"]
        subject = literal(row.get(PATIENT_LINK.get(kind, ""), {}))
        self.included[kind + "/" + row["id"]] = (subject, row.get("total", {}))

    def observe(self, name, row):
        if name not in self.shapes:
            self.shapes[name] = shape(row)
        self.fields[name].update(keys(row))
        stats = self.details[name]
        stats["with_lastUpdated"] += int(bool(row.get("meta", {}).get("lastUpdated")))
        stats["with_versionId"] += int(bool(row.get("meta", {}).get("versionId")))
        if name == EOB:
            # Keep only this bounded cohort until all included targets have arrived.
            self.eobs.append(row)
            return
        if name in PATIENT_LINK:
            self.details[name + "_patient_link"][ref_kind(row.get(PATIENT_LINK[name], {}))] += 1
        if name == "Claim":
            items = row.get("item", [])
            stats["line_count"] += len(items)
            stats["lines_with_net_value"] += sum(amount(i.get("net", {})) is not None for i in items)
            if amount(row.get("total", {})) is not None:
                self.details["claim_total_currency"][currency(row["total"])] += 1
            for item in items:
                self.fields["Claim.item"].update(keys(item))

    def _references(self, row):
        patient = literal(row.get("patient", {}))
        for name, node in links(row):
            kind = ref_kind(node)
            stats = self.refs[name]
            stats["nodes"] += 1
            stats[kind] += 1
            key = literal(node)
            if key:
                self.direct[name][key] += 1
                stats["literal"] += 1
                if name not in ("insurer", "careTeam") and key in self.included:
                    stats["included"] += 1
                    if name in ("encounter", "coverage", "claim"):
                        subject = self.included[key][0]
                        if subject and patient:
                            stats["same_patient" if patient == subject else "different_patient"] += 1
                        else:
                            stats["uncheckable_patient"] += 1
            if name == "coverage" and kind == "contained":
                targets = [c for c in row.get("contained", []) if c.get("resourceType") == "Coverage"
                           and c.get("id") == node["reference"][1:]]
                if len(targets) == 1:
                    stats["contained_resolved"] += 1
                    beneficiary = literal(targets[0].get("beneficiary", {}))
                    if patient and patient == beneficiary:
                        stats["contained_same_patient"] += 1

    def _lines(self, row):
        items = row.get("item", [])
        stats = self.details["lines"]
        stats["count"] += len(items)
        stats["headers_with_items"] += int(bool(items))
        stats["headers_with_encounter"] += int(any(i.get("encounter") for i in items))
        adj = sum(bool(i.get("adjudication")) for i in items)
        stats["headers_any_adjudication"] += int(adj > 0)
        stats["headers_every_line_has_adjudication"] += int(bool(items) and adj == len(items))
        seq = [i.get("sequence") for i in items]
        stats["headers_duplicate_sequence"] += int(len(set(seq)) < len(seq))
        stats["bad_sequence"] += sum(type(v) is not int or v <= 0 for v in seq)
        for item in items:
            self.fields["EOB.item"].update(keys(item))
            codes = item.get("productOrService", {}).get("coding", [])
            stats["coded_service"] += int(any(c.get("code") and c.get("system") for c in codes))
            stats["known_service_system"] += int(any(
                c.get("code") and SERVICES.get(c.get("system")) not in (None, "absent_reason")
                for c in codes))
            stats["multiple_codings"] += int(len(codes) > 1)
            stats["net_value"] += int(amount(item.get("net", {})) is not None)
            stats["dated"] += int(bool(date_month(item.get("servicedDate"))
                                       or date_month(item.get("servicedPeriod", {}).get("start"))))
            for coding in codes:
                self.details["service_codings"][SERVICES.get(coding.get("system"), "other")] += 1

    def _header(self, row):
        labels = {"status": {"active", "cancelled", "draft", "entered-in-error"},
                  "outcome": {"queued", "complete", "error", "partial"},
                  "use": {"claim", "preauthorization", "predetermination"}}
        for field, choices in labels.items():
            self.details["eob_" + field][label(row.get(field), choices)] += 1
        for coding in row.get("type", {}).get("coding", []):
            choice = label(coding.get("code"), {"institutional", "pharmacy", "oral",
                                                 "professional", "vision"})
            self.details["eob_type_codings"][choice] += 1
        for key, value in (("payment_date", row.get("payment", {}).get("date")),
                           ("created", row.get("created")),
                           ("billable_start", row.get("billablePeriod", {}).get("start"))):
            month = date_month(value)
            if month:
                self.details["dates"][key] += 1
                self.months[key].add(month)
        usable = identifiers(row)
        if usable:
            self.id_sets[usable] += 1
        stats = self.details[EOB]
        stats["with_patient_liability_code"] += int(any(
            code.get("code") == "memberliability"
            for node in (row.get("total", []) + row.get("adjudication", []) +
                         [a for i in row.get("item", []) for a in i.get("adjudication", [])])
            for code in node.get("category", {}).get("coding", [])
        ))
        stats["missing_required_header"] += int(any(not row.get(k) for k in REQUIRED))
        stats["with_insurance_array"] += int(bool(row.get("insurance")))
        stats["missing_total_category"] += sum(not t.get("category") for t in row.get("total", []))
        stats["with_carin_profile"] += int(any(
            p.startswith("http://hl7.org/fhir/us/carin-bb/") for p in row.get("meta", {}).get("profile", [])))
        for key, condition in (("contained_coverage", any(ref_kind(i.get("coverage", {})) == "contained"
                                                        for i in row.get("insurance", []))),
                               ("logical_patient", ref_kind(row.get("patient", {})) == "identifier"),
                               ("no_line", not row.get("item"))):
            if condition and key not in self.shapes:
                self.shapes[key] = shape(row)

    def finish(self):
        for eob in self.eobs:
            self._header(eob)
            self._lines(eob)
            self._references(eob)
            claim_key = literal(eob.get("claim", {}))
            linked = self.included.get(claim_key, (None, None))[1]
            self.finance.observe(eob, linked)
        for name, counter in self.direct.items():
            stats = self.refs[name]
            stats["distinct_literal"] = len(counter)
            if name not in ("insurer", "careTeam"):
                stats["distinct_included"] = len(counter.keys() & self.included.keys())
                stats["unresolved_literal"] = stats["literal"] - stats["included"]
            stats["targets_seen_more_than_once"] = sum(n > 1 for n in counter.values())
        counts = list(self.id_sets.values())
        return {
            "top_level_fields": self.fields, "details": self.details, "references": self.refs,
            "business_identifiers": {"with_usable_set": sum(counts), "distinct_sets": len(counts),
                                     "sets_repeated": sum(n > 1 for n in counts),
                                     "rows_in_repeated_sets": sum(n for n in counts if n > 1)},
            "distinct_months": {k: len(v) for k, v in self.months.items()},
            "financial": self.finance.summary(),
            "overlap": overlap(self.eobs, self.included, REQUIRED)
        }
