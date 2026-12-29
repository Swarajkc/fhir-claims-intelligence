import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from payer.common import FHIR, TYPES, read
from payer.extract import extract
from payer.fhir import Hapi, parse_page, safe_next


class BronzeTests(unittest.TestCase):
    def test_exact_json_and_original_number(self):
        raw = '{ "resourceType": "Claim", "amount": 70.1200, "note": "a}b[\\u0020" }'
        page = '{"type":"searchset","resourceType":"Bundle","entry":[{"resource":'+raw+'}]}'
        self.assertEqual(list(parse_page(page.encode()))[0][1], raw)

    def test_external_link_blocked(self):
        for bad in ["http://hapi.fhir.org/baseR4", "https://example.org", "//hapi.fhir.org@evil.test", "/baseR4/Claim"]:
            with self.assertRaises(ValueError):
                safe_next({"link": [{"relation": "next", "url": bad}]}, "Patient")

    @patch("payer.fhir.time.sleep")
    def test_retry_and_timeout(self, sleep):
        http = Mock(headers={})
        http.get.side_effect = [Mock(status_code=429, headers={"Retry-After": "2"}),
                                Mock(status_code=200, content=b"ok")]
        self.assertEqual(Hapi(http).get(FHIR), b"ok")
        sleep.assert_called_once_with(2)

    @patch("payer.fhir.time.sleep")
    def test_repeated_page_stops(self, sleep):
        src = Hapi()
        page = dict(resourceType="Bundle", type="searchset",
                    link=[dict(relation="next", url=FHIR + "?page=2")])
        src.get = Mock(return_value=json.dumps(page).encode())
        with self.assertRaises(ValueError):
            list(src.pages("Patient", "s", "e"))

    def test_resumes_failed_window(self):
        class Fake:
            calls = []
            bad = True

            def check(self):
                pass

            def pages(self, name, start, end):
                self.calls.append(name)
                yield json.dumps(dict(resourceType="Bundle", type="searchset", entry=[
                    dict(resource=dict(resourceType=name, id="one"))])).encode(), (
                        2 if self.bad and name == "Claim" else 1)
        with TemporaryDirectory() as folder:
            root, src = Path(folder), Fake()
            with self.assertRaisesRegex(ValueError, "count mismatch"):
                extract(root, client=src)
            cutoff = read(root / "pending.json")["end"]
            self.assertFalse((root / "bronze.json").exists())
            src.bad = False
            completed = extract(root, client=src)
            self.assertEqual(completed["end"], cutoff)
            self.assertEqual(src.calls.count("ExplanationOfBenefit"), 1)
            self.assertEqual(set(completed["counts"]), set(TYPES))

    def test_outside_window_cannot_advance(self):
        from payer.fhir import original
        r = dict(resourceType="Patient", id="demo", meta={"lastUpdated": "2025-02-01T00:00:00Z"})
        run = dict(start="2025-01-01T00:00:00Z", end="2025-02-01T00:00:00Z",
                   source_system=FHIR, batch_id="b")
        with self.assertRaisesRegex(ValueError, "ignored update bounds"):
            original("Patient", json.dumps(r), r, run, 1, 0, run["end"])

    def test_incremental_requires_previous_commit(self):
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "baseline"):
                extract(Path(folder), "demo", "incremental")

    def test_fixture_changes_one_version_and_one_dollar(self):
        from payer.synthetic import records
        old = next(x for x in records() if x['id'] == 'e1')
        new = next(x for x in records(2) if x['id'] == 'e1')
        self.assertNotEqual(old['meta']['versionId'], new['meta']['versionId'])
        self.assertEqual(new['payment']['amount']['value'] - old['payment']['amount']['value'], 1)

    def test_malformed_entry_is_preserved(self):
        raw = '{"fullUrl":"urn:example:missing"}'
        page = '{"type":"searchset","resourceType":"Bundle","entry":['+raw+']}'
        self.assertEqual(list(parse_page(page.encode())), [(None, raw)])
