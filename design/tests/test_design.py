"""Network-free checks of the reviewed model, validation queries and Phase 1 constraints."""
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contract import HOME, deliverables, load, validate
from scenarios import FAULTS, queries


class DesignTests(unittest.TestCase):
    def setUp(self):
        self.tables = load()

    def test_generated_files_match_contract(self):
        validate(self.tables)
        for filename, content in deliverables(self.tables).items():
            self.assertEqual((HOME / filename).read_text(encoding="utf-8"), content)

    def test_cross_snapshot_join_rejected(self):
        self.tables["silver_claim_line"]["links"][0]["columns"] = ["eob_key"]
        with self.assertRaises(ValueError):
            validate(self.tables)

    def test_missing_required_table(self):
        del self.tables["gold_service_category"]
        with self.assertRaises(ValueError):
            validate(self.tables)

    def test_required_key(self):
        self.tables["silver_claim"]["columns"]["eob_key"]["nullable"] = True
        with self.assertRaises(ValueError):
            validate(self.tables)

    def test_private_rows_never_exported(self):
        self.tables["gold_patient_utilization"]["serve"] = "aggregate"
        with self.assertRaises(ValueError):
            validate(self.tables)

    def test_reject_identifier_in_export(self):
        self.tables["gold_claims_summary"]["columns"]["patient_key"] = {"type": "STRING", "nullable": True}
        with self.assertRaises(ValueError):
            validate(self.tables)

    def test_header_has_no_line_or_amount_dimension(self):
        header = self.tables["gold_claims_summary"]
        self.assertFalse({"currency", "service_group", "line_sequence", "amount_value"} & header["columns"].keys())
        self.assertIn("currency", self.tables["gold_monthly_expenditure"]["key"])
        self.assertIn("metric_code", self.tables["gold_monthly_expenditure"]["key"])

    def test_subcent_money_and_aggregate_precision(self):
        self.assertEqual("DECIMAL(34,16)", self.tables["silver_amount"]["columns"]["amount_value"]["type"])
        self.assertEqual("DECIMAL(38,16)", self.tables["gold_monthly_expenditure"]["columns"]["total_value"]["type"])

    def test_phase1_evidence_constraints(self):
        profile = json.loads((HOME.parent / "evidence/profile.json").read_text(encoding="utf-8"))
        self.assertEqual(profile["overlap"]["standalone_coverage"], 0)
        self.assertEqual(profile["overlap"]["with_payment_date"], 0)
        self.assertIn("owner_eob_key", self.tables["silver_coverage"]["columns"])
        self.assertTrue(self.tables["silver_claim"]["columns"]["payment_date"]["nullable"])
        self.assertLess(profile["details"]["lines"]["headers_with_items"],
                        profile["inventory"]["ExplanationOfBenefit"]["matched"])

    def test_queries_have_faults_and_snapshot_filter(self):
        self.assertEqual(queries().keys(), FAULTS.keys())
        for text in queries().values():
            self.assertIn(":snapshot_id", text)
            self.assertNotIn(";", text)


if __name__ == "__main__":
    unittest.main()
