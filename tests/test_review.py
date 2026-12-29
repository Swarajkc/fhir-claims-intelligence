"""Aggregate analytics, sparse samples, leakage, arithmetic and API boundaries."""
from decimal import Decimal
import tempfile
import unittest
from pathlib import Path
import httpx

from payer.api import make_app
from payer.common import HOME
from payer.review import workload, review, decompose, following, previous
from payer.store import bundle


class Tests(unittest.TestCase):
    def setUp(self):
        self.data = bundle(HOME / "samples", "demo")

    def test_workload(self):
        w = review(self.data)["workload"]
        self.assertEqual((w["regression_mae"], w["naive_mae"]), (9.16, 12.67))
        self.assertEqual((w["forecast"],w["target"],w["method"],w["historical"]), (147,"2026-01","linear",True))
        self.assertEqual(len(w["trials"]), 6)

    def test_sparse(self):
        self.assertIsNone(review(bundle(HOME / "samples","hapi"))["workload"]["forecast"])
        self.assertFalse(workload({}, "2026-12")["trials"])

    def test_no_future_or_current_leakage(self):
        counts = {f"2025-{m:02}": 100+m for m in range(1,13)}
        before = workload(counts, "2026-01")
        counts.update({"2026-01": 900, "UNKNOWN": 500, "2026-02": 350})
        self.assertEqual(before, workload(counts,"2026-01"))
        counts["2025-12"] = 55
        after = workload(counts,"2026-01")
        self.assertEqual([t["estimate"] for t in before["trials"]], [t["estimate"] for t in after["trials"]])

    def test_gaps_and_fallback(self):
        counts = {f"2025-{m:02}": 45 for m in range(1,13)}
        self.assertEqual(workload(counts, "2026-01")["method"],"last_month")
        counts["2025-04"]=29
        self.assertIsNone(workload(counts,"2026-01")["forecast"])
        del counts["2025-04"]
        self.assertIsNone(workload(counts,"2026-01")["forecast"])

    def test_payments(self):
        comparisons = review(self.data)["comparisons"]
        self.assertEqual(len(comparisons),11)
        r = comparisons[0]
        self.assertEqual((r["volume"],r["average"],r["delta"],r["missing_dates"]),("4515.50","-7758.50","-3243.00",22))
        for r in comparisons:
            self.assertEqual(Decimal(r["volume"])+Decimal(r["average"]), Decimal(r["new_amount"])-Decimal(r["old_amount"]))

    def test_cross_year_currencies_and_rounding(self):
        self.assertEqual(previous("2026-01"),"2025-12")
        self.assertEqual(following("2025-12"),"2026-01")
        a = dict(currency="USD",total_value="1.005",dated_payments=1,observed_eobs=3,billing_month="2025-12")
        b = dict(a, total_value="0",observed_eobs=2,billing_month="2026-01")
        self.assertEqual(decompose(a,b)["delta"],"-1.01")
        for kw in (dict(currency="EUR"), dict(observed_eobs=0),dict(billing_month="2026-02")):
            with self.assertRaises(ValueError):
                decompose(a,dict(b,**kw))

    def test_skip_missing_month(self):
        self.data["financials"] = [r for r in self.data["financials"] if r["billing_month"]!="2025-11"]
        self.assertEqual(review(self.data)["comparisons"][0]["month"], "2025-10")

    def test_no_disallowed_features(self):
        original = review(self.data)
        for key in ("utilization","providers","services","quality"):
            del self.data[key]
        self.assertEqual(review(self.data),original)


class Api(unittest.IsolatedAsyncioTestCase):
    async def test_pinned_review(self):
        with tempfile.TemporaryDirectory() as folder:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=make_app(Path(folder))),
                                         base_url="http://127.0.0.1") as c:
                data = (await c.get("/api/v1/review?source=demo")).json()
                self.assertEqual(data["workload"]["forecast"],147)
                for key in ("patient_key","provider_alias","raw_json","resource_id"):
                    self.assertNotIn(key,str(data))
                self.assertEqual((await c.get("/api/v1/review?source=demo&snapshot_id="+"f"*24)).status_code,409)
                self.assertEqual((await c.get("/api/v1/review?patient_key=bad")).status_code,422)
                self.assertEqual((await c.post("/api/v1/review")).status_code,405)
