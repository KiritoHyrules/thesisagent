"""Final G2 closure: typed identifiers and pending semantic findings.

Uses the preserved real runs as labeled fixtures. No network, no modifications
to the original run files.
"""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from src.evaluation import verify_report_integrity
from src.pipeline import (
    _generate_report,
    _semantic_pending_findings,
    _status_from_findings,
)
from src.validation import validate_proposal

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "g2_run_v18" / "run.json"


class IdentifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def _validate(self, draft):
        return validate_proposal(draft, self.data["task"], self.data["evidence"], [])

    def test_line_id_is_not_a_bibliographic_reference(self):
        result = self._validate(self.data["draft"])
        codes = [f["code"] for f in result["findings"]]
        self.assertNotIn("REF_UNKNOWN", codes)
        self.assertIn("LINE_ID_AS_REFERENCE", codes)
        self.assertTrue(result["checks"]["refs_valid"])

    def test_unknown_document_id_remains_critical(self):
        draft = copy.deepcopy(self.data["draft"])
        draft["selected"]["reference_ids"] = ["Dffffffffffffffff"]
        result = self._validate(draft)
        self.assertIn("REF_UNKNOWN", [f["code"] for f in result["findings"]])
        self.assertFalse(result["checks"]["refs_valid"])

    def test_unknown_line_id_is_a_warning_not_ref_unknown(self):
        draft = copy.deepcopy(self.data["draft"])
        draft["selected"]["reference_ids"] = ["Lffffffffffff", "D622b1aae890b9e98"]
        result = self._validate(draft)
        codes = [f["code"] for f in result["findings"]]
        self.assertIn("LINE_ID_AS_REFERENCE", codes)
        self.assertIn("LINE_ID_UNKNOWN", codes)
        self.assertNotIn("REF_UNKNOWN", codes)
        self.assertTrue(result["checks"]["refs_valid"])

    def test_control_k_has_explicit_scope_and_checks_both_namespaces(self):
        report = _generate_report(self.data)
        integrity = verify_report_integrity(report, self.data["draft"], self.data["evidence"])
        self.assertTrue(integrity["valid"])
        self.assertEqual(integrity["scope"], "document_and_research_line_ids")
        self.assertIn("L8e892736c917", integrity["cited_line_ids"])
        self.assertEqual(integrity["unauthorized_line_ids"], [])

        bad_line = verify_report_integrity(
            report + "\nLffffffffffff\n", self.data["draft"], self.data["evidence"]
        )
        self.assertFalse(bad_line["valid"])
        self.assertEqual(bad_line["unauthorized_line_ids"], ["Lffffffffffff"])

        bad_doc = verify_report_integrity(
            report + "\nDfffffffffffffff1\n", self.data["draft"], self.data["evidence"]
        )
        self.assertFalse(bad_doc["valid"])
        self.assertEqual(bad_doc["unauthorized_ids"], ["Dfffffffffffffff1"])


class PendingSemanticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_real_v18_final_validation_lost_initial_semantics(self):
        final_codes = {
            f.get("code") for f in (self.data["validation_final"].get("findings") or [])
        }
        self.assertNotIn("DATA_AVAILABILITY_RISK", final_codes)
        self.assertNotIn("METHODOLOGICAL_ALIGNMENT", final_codes)
        self.assertNotIn("PLAN_FEASIBILITY", final_codes)

    def test_pending_helper_preserves_initial_semantics(self):
        pending = _semantic_pending_findings(
            self.data["validation_initial"], self.data["validation_final"]
        )
        codes = {f.get("code") for f in pending}
        self.assertTrue({"DATA_AVAILABILITY_RISK", "METHODOLOGICAL_ALIGNMENT",
                         "PLAN_FEASIBILITY"} <= codes)
        self.assertIn("SEMANTIC_REVIEW_PENDING", codes)
        self.assertTrue(all(f.get("pending") is True for f in pending))

        combined = list(self.data["validation_final"].get("findings") or []) + pending
        self.assertEqual(
            _status_from_findings(combined, self.data["validation_final"].get("checks") or {}),
            "REVISE",
        )

    def test_present_final_finding_is_not_duplicated_as_pending(self):
        initial = {
            "findings": [
                {"code": "DATA_AVAILABILITY_RISK", "field": "data_requirements",
                 "severity": "CRITICAL", "source": "semantic", "message": "m", "action": "a"},
            ]
        }
        final = {
            "findings": [
                {"code": "DATA_AVAILABILITY_RISK", "field": "data_requirements",
                 "severity": "WARNING", "source": "semantic", "message": "resolved", "action": "a"},
            ]
        }
        pending = _semantic_pending_findings(initial, final)
        self.assertEqual([f.get("code") for f in pending], [])


if __name__ == "__main__":
    unittest.main()
