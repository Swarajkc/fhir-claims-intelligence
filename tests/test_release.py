"""Aggregate boundary, resilience and public sample math. All tests run offline."""
from decimal import Decimal
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

import httpx

from export_viewer import render
from payer.api import make_app
from payer.common import HOME, read
from payer.store import PANELS, Unavailable, opened, bundle, create_store
from payer.synthetic import records


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_checked_snapshot_fallback(self):
        for source in ("demo", "hapi"):
            data = bundle(self.base, source)
            self.assertTrue(data["meta"]["packaged"])
            self.assertEqual(data["meta"]["foreign_keys_checked"], 13)
            self.assertFalse(any(data["meta"]["checks"].values()))
            for panel, (_, fields) in PANELS.items():
                self.assertEqual(list(data[panel][0]), fields.split())

    def test_offline_document_pins_packaged_examples(self):
        html = render()
        self.assertIn("connect-src 'none'", html)
        self.assertIn("script-src 'sha256-", html)
        self.assertNotIn("raw_json", html)
        self.assertIn('"packaged":true', html)
        self.assertNotIn("patient_key", html)

    def test_aggregate_only_and_read_only(self):
        with opened(self.base, "hapi") as (db, meta):
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
            self.assertEqual({x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")},
                             set(PANELS) | {"metadata"})
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("CREATE TABLE impossible(a int)")

    def test_corrupt_local_release_stops_serving(self):
        shutil.copytree(HOME/"samples/demo", self.base/"demo")
        f = next((self.base/"demo/serving").glob("*.sqlite"))
        with f.open("ab") as fp:
            fp.write(b"test corruption")
        with self.assertRaises(Unavailable):
            bundle(self.base, "demo")

    def test_incomplete_export_keeps_previous_release(self):
        shutil.copytree(HOME/"samples/demo", self.base/"demo")
        folder = self.base/"demo/serving"
        original = (folder / "current.json").read_bytes()
        data = bundle(self.base,"demo")
        meta = {**data["meta"], "snapshot_id":"a"*24}
        tables = {name:[tuple(r.values()) for r in data[name]] for name in PANELS}
        counts = {k:len(v) for k,v in tables.items()}
        counts["people"] = sum(v[-1] for v in tables["utilization"])
        tables["providers"] = []
        with self.assertRaisesRegex(ValueError,"Serving counts failed"):
            create_store(folder,meta,tables,counts)
        self.assertEqual(original,(folder/"current.json").read_bytes())
        self.assertEqual(bundle(self.base,"demo"),data)

    def test_unvalidated_manifest_refused(self):
        with self.assertRaises(ValueError):
            create_store(self.base, {"snapshot_id":"d"*24,"state":"CANDIDATE"}, {}, {})

    def test_demo_money_against_generated_inputs(self):
        data = bundle(self.base,"demo")
        expected = {}
        for r in records():
            if r.get("resourceType") != "ExplanationOfBenefit" or not r.get("provider"):
                continue
            if r["status"]!="active" or r.get("outcome")!="complete":
                continue
            month = r.get("billablePeriod",{}).get("start","UNKNOWN")[:7]
            a = r["payment"]["amount"]["value"]
            expected[month] = expected.get(month,Decimal(0)) + Decimal(a)
        actual = {r["billing_month"]:Decimal(r["total_value"]) for r in data["financials"]
                  if r["metric_code"]=="REPORTED_PAYMENT"}
        self.assertEqual(actual,expected)
        self.assertEqual(sum(actual.values()),Decimal("422511"))

    def test_hapi_saved_counts(self):
        q = bundle(self.base, "hapi")
        self.assertEqual(sum(x["eob_count"] for x in q["claims"]),1918)
        self.assertEqual(sum(x["line_count"] for x in q["services"]),4654)
        high = next(x for x in q["quality"] if x["rule_code"]=="PAYMENT_ABOVE_SUBMITTED")
        self.assertEqual((high["affected"], high["denominator"]), (880,1629))
        payments = [x for x in q["financials"] if x["metric_code"]=="REPORTED_PAYMENT"]
        self.assertEqual(sum(Decimal(x["total_value"]) for x in payments),Decimal("6955789.31400000031944"))
        self.assertEqual(sum(x["observed_eobs"] for x in payments),1650)


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=make_app(self.root)),
                                        base_url="http://127.0.0.1:8000")
        self.addAsyncCleanup(self.client.aclose)

    async def test_filters_and_snapshot_pin(self):
        x = await self.client.get("/api/v1/financials?metric_code=MEMBER_LIABILITY")
        self.assertEqual(x.json()["status"],"unavailable")
        y = await self.client.get("/api/v1/financials?source=demo&metric_code=MEMBER_LIABILITY")
        self.assertEqual(y.json()["status"],"available")
        z = await self.client.get("/api/v1/claims?snapshot_id=" + "f"*24)
        self.assertEqual(z.status_code,409)

    async def test_no_raw_paths_or_writes(self):
        for path in ("/api/v1/patients", "/bronze/bronze_eob", "/data", "/samples", "/api/v1/sql"):
            self.assertEqual((await self.client.get(path)).status_code,404)
        self.assertEqual((await self.client.post("/api/v1/claims")).status_code,405)

    async def test_bad_input_not_reflected(self):
        for query in ("patient_id=private-test","start=2026-13","start=2025-11&end=2025-02","source=other"):
            r = await self.client.get("/api/v1/claims?"+query)
            self.assertEqual(r.status_code,422)
            self.assertNotIn("private-test",r.text)

    async def test_local_origin_headers(self):
        for hdr, code in [({"Host":"external.invalid"},400),({"Origin":"https://external.invalid"},403),
                          ({"Sec-Fetch-Site":"cross-site"},403)]:
            self.assertEqual((await self.client.get("/api/v1/panels",headers=hdr)).status_code,code)
        r = await self.client.get("/api/v1/panels")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.headers["Cache-Control"],"no-store")
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        for name in ("patient_key","raw_json","resource_id","bronze_key","provider_ref"):
            self.assertNotIn(name,r.text)

    async def test_failure_is_closed(self):
        p = self.root / "hapi/serving"
        p.mkdir(parents=True)
        (p/"current.json").write_text('{"snapshot_id":"../../invalid"}')
        self.assertEqual((await self.client.get("/health/ready")).status_code,503)
