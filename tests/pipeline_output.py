"""Requires a fresh synthetic revision-1 release at CLAIMS_TEST_LAKE."""
from decimal import Decimal
import os
from pathlib import Path
import unittest

from payer.store import bundle
from payer.review import review


class LiveRelease(unittest.TestCase):
    def test_fresh_release(self):
        root = Path(os.environ["CLAIMS_TEST_LAKE"]).resolve()
        data = bundle(root, "demo")
        self.assertFalse(data["meta"]["packaged"])
        self.assertEqual(len(data["meta"]["checks"]), 15)
        self.assertEqual(data["meta"]["reconciled"]["ExplanationOfBenefit"], 1378)
        paid = sum(Decimal(r["total_value"]) for r in data["financials"]
                   if r["metric_code"] == "REPORTED_PAYMENT" and r["currency"] == "USD")
        self.assertEqual(paid, Decimal("422511"))
        self.assertEqual(sum(r["line_count"] for r in data["services"]), 2568)
        self.assertEqual(review(data)["comparisons"][0]["delta"], "-3243.00")
