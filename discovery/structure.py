"""Retain a structural view of a sample, without primitive source values."""
import re
from decimal import Decimal

from .probe import BASE

# Keep only reviewed FHIR element names in public examples. Unknown keys are counted
# under _other in field inventories. Each array shows just its first member.
KEYS = set("""
resourceType id meta versionId lastUpdated source profile tag system code display
identifier use value name family given text telecom address line city state postalCode
active birthDate gender deceasedBoolean maritalStatus contact communication language
status type subType class subject patient period start end participant individual
serviceProvider location reference beneficiary subscriber subscriberId relationship
policyHolder payor order costToBeneficiary valueMoney currency valueQuantity
billablePeriod created insurer provider priority outcome disposition referral
facility supportingInfo sequence diagnosis diagnosisCodeableConcept procedure
diagnosisReference procedureCodeableConcept procedureReference category coding
careTeam role insurance focal coverage claim claimResponse item careTeamSequence
diagnosisSequence procedureSequence informationSequence productOrService
servicedDate servicedPeriod locationCodeableConcept locationReference revenue
modifier bodySite subSite quantity factor unit unitPrice net encounter adjudication
reason amount total payment date adjustment adjustmentReason contained extension
url valueCodeableConcept reasonCode serviceType account statusHistory detail
subDetail addItem processNote payee party formCode benefitBalance paymentStatus
valueString valueCode valueReference providerReference prescription rank
""".split())


def shape(raw):
    if isinstance(raw, dict):
        return {k: shape(v) for k, v in raw.items() if k in KEYS}
    if isinstance(raw, list):
        return [shape(raw[0])] if raw else []
    if isinstance(raw, bool):
        return "<boolean>"
    if isinstance(raw, (int, Decimal, float)):
        return "<number>"
    return "<null>" if raw is None else "<string>"


def keys(raw):
    return {key if key in KEYS else "_other" for key in raw}


def label(value, options):
    if not value:
        return "missing"
    return value if value in options else "other"


def literal(node):
    """Only direct local, unversioned targets are tested against _include."""
    ref = node.get("reference", "")
    if ref.startswith(BASE + "/"):
        ref = ref[len(BASE) + 1:]
    if re.fullmatch(r"[A-Z][A-Za-z]+/[A-Za-z0-9.-]{1,64}", ref):
        return ref
    return None


def ref_kind(node):
    direct = literal(node)
    if direct:
        return label(direct.split("/")[0],
                     {"Patient", "Practitioner", "Organization", "PractitionerRole",
                      "Claim", "Coverage", "Encounter", "Group", "RelatedPerson"})
    if node.get("reference", "").startswith("#"):
        return "contained"
    if node.get("reference"):
        return "other_reference"
    if node.get("identifier"):
        return "identifier"
    return "display_only" if node.get("display") else "missing"
