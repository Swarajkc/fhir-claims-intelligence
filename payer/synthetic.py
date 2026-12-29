"""Deterministic R4-shaped teaching fixtures. No names, addresses or real identifiers."""
from datetime import date
import json

from .common import EOB
from .extract import BASELINE

TOS = "https://bluebutton.cms.gov/resources/variables/line_cms_type_srvc_cd"
HL7 = "http://terminology.hl7.org/CodeSystem/"
CARIN = "http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudication"
VOLUME = [86, 94, 88, 107, 101, 119, 108, 123, 132, 119, 143, 157]


def code(system, val):
    return {"coding": [{"system": system, "code": str(val)}]}


def ref(text):
    return {"reference": text}


def amount(value):
    return {"value": value, "currency": "USD"}


def total(metric, value, system=HL7 + "adjudication"):
    return {"category": code(system, metric), "amount": amount(value)}


def record(kind, rid, version=1, **rest):
    return {"resourceType": kind, "id": rid,
            "meta": {"versionId": str(version), "lastUpdated": f"2026-01-0{version}T00:00:00Z"},
            **rest}


def records(revision=1):
    insurer = ref("Organization/payer")
    for i in range(1, 181):
        yield record("Patient", f"p{i}", active=True)
        yield record("Coverage", f"c{i}", beneficiary=ref(f"Patient/p{i}"), status="active", payor=[insurer])
    counter = 0
    for month, n in enumerate(VOLUME, 1):
        for day in range(n):
            counter += 1
            i = counter
            changed = i == 1 and revision >= 2
            version = 2 if changed else 1
            p = (i * 31 + month * 11) % 180 + 1
            patient = ref(f"Patient/p{p}")
            provider = ref("Organization/o" + str(1 + (i * 19 % 37) % 10))
            when = date(2025, month, (day % 27) + 1).isoformat()
            yield record("Encounter", f"v{i}", subject=patient, status="finished",
                         period={"start": when, "end": when}, serviceProvider=provider,
                         **{"class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB"}})
            service = ["1", "5", "1", "4", "2", "1", "3", "1", "5", "7", "1", "4"][(i * 7 + month) % 12]
            # Every 37th entry exercises an unreviewed code without inventing a mapping.
            category = code(TOS, service) if i % 37 else code("urn:example:unmapped", "other")
            count = 1 + i % 3
            unit = [0, 150, 960, 180, 420, 95, 250, 315][int(service)] + (i * 7) % 53
            billed = count * unit
            eligible = billed * 8 // 10
            payment = (eligible * 3 // 4 if i % 19 else 0) + int(changed)
            items = [{"sequence": seq, "category": category,
                      "productOrService": code("urn:example:procedure", "A" + service),
                      "encounter": [ref(f"Encounter/v{i}")], "servicedDate": when,
                      "quantity": {"value": 1}, "net": amount(unit)} for seq in range(1, count + 1)]
            insurance = [{"sequence": 1, "focal": True, "coverage": ref(f"Coverage/c{p}")}]
            common = dict(status="active", use="claim", patient=patient, created=when, provider=provider,
                          type=code(HL7 + "claim-type", "professional" if i % 3 else "institutional"),
                          insurer=insurer, billablePeriod={"start": when, "end": when})
            yield record("Claim", f"s{i}", **common, priority=code(HL7 + "processpriority", "normal"),
                         insurance=insurance, item=items, total=amount(billed + int(i % 71 == 0)))
            eob = record(EOB, f"e{i}", version, **common, claim=ref(f"Claim/s{i}"),
                         identifier=[{"system": "urn:example:eob", "value": str(i - int(i % 91 == 0))}],
                         insurance=[{"focal": True, "coverage": ref(f"Coverage/c{p}")}],
                         outcome="complete", item=items,
                         total=[total("submitted", billed), total("eligible", eligible),
                                total("benefit", payment), total("memberliability", eligible - payment, CARIN)],
                         payment={"amount": amount(payment), "date": when})
            if i % 4 == 0:
                eob["contained"] = [{"resourceType": "Coverage", "id": "plan", "status": "active",
                                     "beneficiary": patient, "payor": [insurer]}]
                eob["insurance"][0]["coverage"] = ref("#plan")
            if i % 6 == 0:
                del eob["payment"]["date"]
            if i % 17 == 0:
                eob["status"] = "cancelled"
            if i % 31 == 0:
                eob["outcome"] = "partial"
            if i % 61 == 0:
                eob["provider"] = {"display": "Unknown demo provider"}
            if i % 79 == 0:
                del eob["billablePeriod"]
            if i % 113 == 0:
                del eob["provider"]
            yield eob
    # Intentionally defective records exercise quarantine without contributing dollars.
    yield {"resourceType": "Patient", "active": True}
    yield record(EOB, "invalid", status="active", use="claim")


class Synthetic:
    """Deterministic change stream. In revision 2 one EOB's payment increases by USD 1."""
    def __init__(self, revision, previous):
        self.revision, self.previous = revision, previous

    def check(self):
        pass

    def pages(self, name, start, end):
        data = [row for row in records(self.revision) if row["resourceType"] == name and (
            start == BASELINE or (self.previous < self.revision and row.get("id") == "e1"))]
        for pos in range(0, len(data) or 1, 250):
            yield json.dumps({"resourceType": "Bundle", "type": "searchset", "total": len(data),
                              "entry": [{"resource": x} for x in data[pos:pos+250]]}).encode(), len(data)
