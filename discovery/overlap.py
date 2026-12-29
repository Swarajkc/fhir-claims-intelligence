"""How often do the reference and amount fields coexist on one EOB?"""
from .finance import amount, currency, unique_usd
from .structure import literal, ref_kind


def overlap(eobs, included, required):
    """A feasibility check only. Do not treat the selected EOBs as unique paid claims."""
    counts = dict(linked=0, standalone_coverage=0, contained_coverage=0,
                  with_usd_amounts=0, with_payment_date=0, zero_payment=0)
    patients, providers, claims = set(), set(), set()
    for row in eobs:
        patient = literal(row.get("patient", {}))
        provider = literal(row.get("provider", {}))
        claim = literal(row.get("claim", {}))
        if (not patient or not patient.startswith("Patient/") or patient not in included
                or provider not in included
                or ref_kind(row.get("provider", {})) not in {"Organization", "Practitioner", "PractitionerRole"}):
            continue

        def same_patient(target, kind):
            return bool(target and target.startswith(kind + "/") and
                        target in included and included[target][0] == patient)

        if not same_patient(claim, "Claim"):
            continue
        if not any(same_patient(literal(enc), "Encounter")
                   for item in row.get("item", []) for enc in item.get("encounter", [])):
            continue
        coverages = [i.get("coverage", {}) for i in row.get("insurance", [])]
        standalone = any(same_patient(literal(node), "Coverage") for node in coverages)
        fragments = {node["reference"][1:] for node in coverages if ref_kind(node) == "contained"}
        contained = any(c.get("resourceType") == "Coverage" and c.get("id") in fragments
                        and literal(c.get("beneficiary", {})) == patient
                        for c in row.get("contained", []))
        if not (standalone or contained):
            continue
        counts["linked"] += 1
        counts["standalone_coverage"] += int(standalone)
        counts["contained_coverage"] += int(contained)
        payment = row.get("payment", {})
        money = payment.get("amount", {})
        if (row.get("status") != "active" or row.get("use") != "claim"
                or row.get("outcome") != "complete" or not all(row.get(k) for k in required)
                or unique_usd(row.get("total", []), {"hl7.submitted"}) is None
                or currency(money) != "USD" or amount(money) is None):
            continue
        counts["with_usd_amounts"] += 1
        counts["with_payment_date"] += int(bool(payment.get("date")))
        counts["zero_payment"] += int(amount(money) == 0)
        patients.add(patient)
        providers.add(provider)
        claims.add(claim)
    counts.update(usd_patients=len(patients), usd_providers=len(providers), usd_claims=len(claims))
    return counts
