"""Small synthetic fragments exercise edge cases. They are not evidence of HAPI volume."""
import json
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import requests

from discovery.finance import CARIN, CMS, HL7, VARIABLE, Finances, unique_usd
from discovery.observations import Observations, date_month
from discovery.probe import BASE, EOB, ProbeError, capabilities, count, inspect_resource, next_url
from discovery.structure import literal, ref_kind, shape
from validate import checks

ROOT = Path(__file__).resolve().parents[1]


def response(obj, status=200):
    return Mock(status_code=status, json=Mock(return_value=obj))


def money(value, iso="USD"):
    return {"currency": iso, "value": Decimal(value)}


def total(value, code="submitted", system=HL7, iso="USD"):
    return {"category": {"coding": [{"system": system, "code": code}]},
            "amount": money(value, iso)}


def bundle(*resources, next_page=None):
    result = {"resourceType": "Bundle", "type": "searchset",
              "entry": [{"resource": r, "search": {"mode": m}} for m, r in resources]}
    if next_page:
        result["link"] = [{"relation": "next", "url": next_page}]
    return result


def eob():
    return {"resourceType": EOB, "id": "test", "patient": {"reference": "Patient/p"},
            "provider": {"reference": "Organization/o"}, "claim": {"reference": "Claim/c"},
            "insurance": [{"coverage": {"reference": "#cov"}}],
            "contained": [{"resourceType": "Coverage", "id": "cov",
                           "beneficiary": {"reference": "Patient/p"}}],
            "item": [{"sequence": 1, "encounter": [{"reference": "Encounter/e"}],
                      "adjudication": [total("4.32")]}],
            "status": "active", "use": "claim", "outcome": "complete", "type": {"text": "test"},
            "insurer": {"display": "test"}, "created": "2021-02-28",
            "total": [total("4.32")], "payment": {"amount": money("0")}}


def observe_one(row):
    o = Observations()
    o.observe(EOB, row)
    for kind, key in [("Patient", "p"), ("Organization", "o"), ("Claim", "c"), ("Encounter", "e")]:
        o.include({"resourceType": kind, "id": key, "patient": {"reference": "Patient/p"},
                   "subject": {"reference": "Patient/p"}})
    return o.finish()


class SearchTests(unittest.TestCase):
    def test_http_error_does_not_expose_body(self):
        c = Mock()
        c.get.return_value = response({"diagnostics": "secret"}, 503)
        with self.assertRaisesRegex(ProbeError, "503") as error:
            count(c, EOB)
        self.assertNotIn("secret", str(error.exception))

    def test_timeout_does_not_expose_url(self):
        c = Mock()
        c.get.side_effect = requests.Timeout("token-secret")
        with self.assertRaisesRegex(ProbeError, "Timeout") as error:
            count(c, EOB)
        self.assertNotIn("secret", str(error.exception))

    def test_invalid_json(self):
        c = Mock()
        c.get.return_value.status_code = 200
        c.get.return_value.json.side_effect = ValueError("private body")
        with self.assertRaisesRegex(ProbeError, "invalid JSON"):
            count(c, EOB)

    def test_no_count_missing_count_and_wrong_bundle_stop(self):
        c = Mock()
        for value in [dict(bundle(), total=0), bundle(), {"resourceType": "OperationOutcome"},
                      {"resourceType": "Bundle", "type": "collection"}]:
            c.get.return_value = response(value)
            with self.assertRaises(ProbeError):
                count(c, EOB)

    def test_r5_not_accepted(self):
        c = Mock()
        c.get.return_value = response({"resourceType": "CapabilityStatement", "fhirVersion": "5.0.0"})
        with self.assertRaises(ProbeError):
            capabilities(c)

    def test_next_scoped(self):
        for url in ("https://example.org/baseR4", "http://hapi.fhir.org/baseR4",
                    BASE + "/Patient", BASE + "/oops"):
            with self.assertRaises(ProbeError):
                next_url(bundle(next_page=url), EOB)

    def test_paginated_matches_exclude_includes(self):
        c, obs = Mock(), Observations()
        url = BASE + "?_getpages=opaque"
        c.get.side_effect = [
            response(dict(bundle(), total=2)),
            response(bundle(("match", {"resourceType": EOB, "id": "a"}),
                            ("include", {"resourceType": "Patient", "id": "test"}), next_page=url)),
            response(bundle(("match", {"resourceType": EOB, "id": "a"})))]
        result = inspect_resource(c, EOB, {"pages": 2, "page_size": 1}, 0, obs)
        self.assertEqual((result["matched"], result["included_entries"], result["repeated_ids"]), (2, 1, 1))
        self.assertEqual(c.get.call_args.args[0], url)
        self.assertIsNone(c.get.call_args.kwargs["params"])
        self.assertFalse(result["more_pages"])

    def test_page_cycle(self):
        c = Mock()
        doc = bundle(("match", {"resourceType": "Claim"}), next_page=BASE + "?_getpages=x")
        c.get.side_effect = [response(dict(bundle(), total=4)), response(doc), response(doc)]
        with self.assertRaisesRegex(ProbeError, "repeated"):
            inspect_resource(c, "Claim", {"pages": 3, "page_size": 1}, 0, Observations())

    def test_match_wrong_resource_fails(self):
        c = Mock()
        c.get.side_effect = [response(dict(bundle(), total=1)),
                             response(bundle(("match", {"resourceType": "Coverage"})))]
        with self.assertRaises(ProbeError):
            inspect_resource(c, EOB, {"pages": 1, "page_size": 1}, 0, Observations())


class StructureTests(unittest.TestCase):
    def test_reference_forms(self):
        self.assertEqual(literal({"reference": BASE + "/Patient/test-1"}), "Patient/test-1")
        self.assertEqual(ref_kind({"reference": "#x"}), "contained")
        self.assertEqual(ref_kind({"identifier": {"value": "x"}}), "identifier")
        self.assertEqual(ref_kind({"display": "x"}), "display_only")
        for value in ["Patient/a/_history/2", "https://external.test/Patient/a", "urn:uuid:example"]:
            self.assertIsNone(literal({"reference": value}))

    def test_shape_hides_values_and_unreviewed_keys(self):
        sample = {"id": "secret", "secretKey": "secret", "name": [{"family": "secret"}],
                  "active": False, "quantity": {"value": Decimal("999.97")}}
        self.assertEqual(shape(sample), {"id": "<string>", "name": [{"family": "<string>"}],
                                         "active": "<boolean>", "quantity": {"value": "<number>"}})

    def test_empty_header_kept(self):
        p = observe_one({"resourceType": EOB})
        self.assertEqual(p["details"][EOB]["missing_required_header"], 1)
        self.assertEqual(p["references"]["provider"]["missing"], 1)
        self.assertEqual(p["details"]["lines"]["count"], 0)

    def test_contained_coverage_scoped_to_parent(self):
        obj = eob()
        p = observe_one(obj)
        self.assertEqual(p["references"]["coverage"]["contained_same_patient"], 1)
        self.assertEqual(p["overlap"]["with_usd_amounts"], 1)
        self.assertEqual(p["overlap"]["zero_payment"], 1)
        obj["contained"][0]["beneficiary"]["reference"] = "Patient/b"
        self.assertEqual(observe_one(obj)["overlap"]["linked"], 0)
        del obj["contained"]
        self.assertEqual(observe_one(obj)["overlap"]["linked"], 0)

    def test_repeated_line_sequences_and_business_keys(self):
        obs = Observations()
        for key in ("a", "b"):
            obs.observe(EOB, {"id": key, "identifier": [{"system": "test", "value": "secret"}],
                              "item": [{"sequence": 1}, {"sequence": 1}, {}]})
        report = obs.finish()
        self.assertEqual(report["details"]["lines"]["headers_duplicate_sequence"], 2)
        self.assertEqual(report["details"]["lines"]["bad_sequence"], 2)
        self.assertEqual(report["business_identifiers"]["rows_in_repeated_sets"], 2)
        self.assertNotIn("secret", json.dumps(report))

    def test_day_precision(self):
        self.assertEqual(date_month("2024-02-29T20:10:30Z"), "2024-02")
        for value in (None, "2023-02-29", "2024-02"):
            self.assertIsNone(date_month(value))


class FinanceTests(unittest.TestCase):
    def test_reject_ambiguous_other_currency_or_other_system(self):
        for rows in ([total("10"), total("5")], [total("10", iso="INR")],
                     [total("10", system=None)], [{"amount": money("5")}]):
            self.assertIsNone(unique_usd(rows, {"hl7.submitted"}))

    def test_missing_payment_is_not_zero(self):
        f = Finances()
        f.observe({"total": [total("101"), total("55", code="benefit")]}, None)
        self.assertEqual(f.payments["numeric"], 0)
        self.assertEqual(f.payments["zero"], 0)
        self.assertEqual(f.header["hl7.benefit.USD"], 1)

    def test_different_categories_do_not_double_count(self):
        f = Finances()
        obj = eob()
        obj["total"].append(total("0", "paidtoprovider", CARIN))
        obj["item"][0]["adjudication"] = [total("4.32", VARIABLE + "line_sbmtd_chrg_amt", CMS)]
        f.observe(obj, money("4.30"))
        self.assertEqual(f.checks["submitted_vs_lines_equal"], 1)
        self.assertEqual(f.checks["payment_vs_provider_equal"], 1)
        self.assertEqual(f.checks["submitted_vs_claim_over_cent"], 1)
        self.assertEqual(f.lines["cms.line_sbmtd_chrg_amt.USD"], 1)

    def test_incomplete_lines_and_subcent_values(self):
        f = Finances()
        obj = eob()
        obj["item"].append({"sequence": 2})
        obj["payment"]["amount"] = money("1.009")
        f.observe(obj, money("4.3199"))
        self.assertEqual(f.payments["fraction_of_cent"], 1)
        self.assertEqual(f.checks["submitted_vs_claim_within_cent_only"], 1)
        self.assertEqual(f.checks["submitted_vs_lines_comparable"], 0)


class EvidenceTests(unittest.TestCase):
    def test_saved_profile_reconciles_and_corruption_detected(self):
        p = json.loads((ROOT / "evidence/profile.json").read_text(encoding="utf-8"))
        self.assertTrue(all(a is not None and a == b for _, a, b in checks(p)))
        p["inventory"]["Claim"]["matched"] += 1
        self.assertTrue(any(a != b for _, a, b in checks(p)))

    def test_saved_examples_only_contain_type_tokens(self):
        samples = json.loads((ROOT / "evidence/structures.json").read_text(encoding="utf-8"))

        def verify(item):
            if isinstance(item, dict):
                for value in item.values():
                    verify(value)
            elif isinstance(item, list):
                for value in item:
                    verify(value)
            else:
                self.assertIn(item, {"<number>", "<boolean>", "<string>", "<null>"})

        verify(samples)
