"""Profile observed financial evidence. No Gold amounts or imputed values."""
from collections import Counter
from decimal import Decimal

from .structure import label

HL7 = "http://terminology.hl7.org/CodeSystem/adjudication"
CARIN = "http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudication"
CMS = "https://bluebutton.cms.gov/resources/codesystem/adjudication"
VARIABLE = "https://bluebutton.cms.gov/resources/variables/"
SYSTEMS = {HL7: "hl7", CARIN: "carin", CARIN + "Discriminator": "discriminator",
           CMS: "cms", None: "no_system"}
CODES = set("""
submitted eligible benefit copay deductible unallocdeduct tax coinsurance
paidtoprovider paidtopatient paidbypatient memberliability dispensingfee discount
benefitpaymentstatus inoutnetwork line_coinsrnc_amt line_prvdr_pmt_amt
line_sbmtd_chrg_amt line_alowd_chrg_amt line_bene_ptb_ddctbl_amt line_prcsg_ind_cd
""".split())


def amount(money):
    value = money.get("value")
    if type(value) in (Decimal, int) and Decimal(value).is_finite():
        return Decimal(value)
    return None


def categories(row):
    codings = row.get("category", {}).get("coding", [])
    if not codings:
        return {"uncoded"}
    result = set()
    for coding in codings:
        system = SYSTEMS.get(coding.get("system"), "other_system")
        code = coding.get("code", "")
        if system == "cms":
            code = code[len(VARIABLE):] if code.startswith(VARIABLE) else "other"
        result.add(system + "." + label(code, CODES))
    return result


def currency(money):
    return label(money.get("currency"), {"USD", "INR", "CAD", "GBP", "EUR", "SAR", "AUD", "BRL", "JPY", "PKR", "AED", "KES", "BDT"})


def profile_money(rows, histogram):
    """One observation per distinct category on each total/adjudication entry."""
    for row in rows:
        obj = row.get("amount", {})
        suffix = currency(obj) if amount(obj) is not None else "no_amount"
        for category in categories(row):
            histogram[f"{category}.{suffix}"] += 1


def unique_usd(rows, accepted):
    matches = [row.get("amount", {}) for row in rows if categories(row) & accepted]
    if len(matches) == 1 and currency(matches[0]) == "USD":
        return amount(matches[0])
    return None


def compare(values, name, a, b):
    if a is None or b is None:
        return
    values[name + "_comparable"] += 1
    if a == b:
        values[name + "_equal"] += 1
    elif abs(a - b) <= Decimal("0.01"):
        values[name + "_within_cent_only"] += 1
    else:
        values[name + "_over_cent"] += 1


class Finances:
    def __init__(self):
        self.header = Counter()
        self.overall = Counter()
        self.lines = Counter()
        self.checks = Counter()
        self.payments = Counter()

    def observe(self, eob, linked_claim):
        totals = eob.get("total", [])
        profile_money(totals, self.header)
        profile_money(eob.get("adjudication", []), self.overall)
        rows = eob.get("item", [])
        for item in rows:
            profile_money(item.get("adjudication", []), self.lines)

        payment = eob.get("payment", {})
        money = payment.get("amount", {})
        paid = amount(money)
        if paid is not None:
            self.payments["numeric"] += 1
            self.payments[currency(money)] += 1
            self.payments["with_date"] += int(bool(payment.get("date")))
            self.payments["with_billable_start"] += int(bool(eob.get("billablePeriod", {}).get("start")))
            self.payments["zero"] += int(paid == 0)
            self.payments["negative"] += int(paid < 0)
            self.payments["fraction_of_cent"] += int(paid != paid.quantize(Decimal("0.01")))
        if currency(money) == "USD":
            compare(self.checks, "payment_vs_provider", paid,
                    unique_usd(totals, {"carin.paidtoprovider"}))
        # Restrict diagnostic comparisons to one coded USD submission per level.
        submitted = unique_usd(totals, {"hl7.submitted"})
        if linked_claim and currency(linked_claim) == "USD":
            compare(self.checks, "submitted_vs_claim", submitted, amount(linked_claim))
        amounts = [unique_usd(i.get("adjudication", []),
                              {"hl7.submitted", "cms.line_sbmtd_chrg_amt"}) for i in rows]
        if amounts and None not in amounts:
            compare(self.checks, "submitted_vs_lines", submitted, sum(amounts))

    def summary(self):
        return {"total_entries": self.header, "header_adjudication_entries": self.overall,
                "line_adjudication_entries": self.lines, "payment": self.payments,
                "usd_comparisons": self.checks}
