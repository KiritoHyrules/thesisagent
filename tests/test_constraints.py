"""P0.1: explicit natural-language constraints reach TaskSpec.constraints."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.constraints import apply_constraints, extract_declared, normalize_constraints
from src.validation import validate_proposal

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "g2_run_v17" / "run.json"
DEV01 = (
    "Soy estudiante de Ingeniería de Sistemas con experiencia en Python y pandas. "
    "Quiero desarrollar una tesis en analítica de datos e IA aplicada a la predicción de "
    "deserción estudiantil universitaria usando datos públicos abiertos, con un plazo de "
    "4 meses y presupuesto S/0."
)


class ExtractTests(unittest.TestCase):
    def test_dev01_text_yields_declared_constraints(self):
        declared = extract_declared(DEV01)
        self.assertEqual(declared["months"], 4)
        self.assertEqual(declared["budget"], 0)
        self.assertEqual(declared["data_access"], "Solo fuentes públicas")
        self.assertIn("Solo datos públicos", declared["data_constraints"])

    def test_zero_budget_is_not_confused_with_a_missing_value(self):
        self.assertEqual(extract_declared("presupuesto S/0")["budget"], 0)
        self.assertEqual(extract_declared("costo cero")["budget"], 0)
        self.assertIsNone(extract_declared("sin restricciones de costo")["budget"])

    def test_omitted_constraints_are_unknown(self):
        declared = extract_declared("Quiero investigar deserción estudiantil")
        self.assertIsNone(declared["months"])
        self.assertIsNone(declared["budget"])
        self.assertIsNone(declared["data_access"])
        self.assertEqual(declared["data_constraints"], [])


class NormalizeTests(unittest.TestCase):
    def test_form_and_text_merge_with_sources(self):
        request = {"query": DEV01, "months": None, "budget": None,
                   "data_access": None, "data_constraints": [], "hardware": None, "skills": []}
        constraints, sources, conflicts = normalize_constraints(request, {"scope": ""})
        self.assertEqual(constraints["months"], 4)
        self.assertEqual(constraints["budget"], 0)
        self.assertEqual(constraints["data_access"], "Solo fuentes públicas")
        self.assertEqual(sources["months"], "texto")
        self.assertEqual(sources["budget"], "texto")
        self.assertEqual(conflicts, [])

    def test_form_wins_and_conflict_is_reported(self):
        request = {"query": DEV01, "months": 6, "budget": 0,
                   "data_access": "Solo fuentes públicas", "data_constraints": [],
                   "hardware": None, "skills": ["Python"]}
        constraints, sources, conflicts = normalize_constraints(request, {"scope": ""})
        self.assertEqual(constraints["months"], 6)
        self.assertEqual(sources["months"], "formulario")
        self.assertEqual(conflicts[0]["field"], "months")
        self.assertEqual(conflicts[0]["form"], 6)
        self.assertEqual(conflicts[0]["text"], 4)

    def test_fixture_task_is_normalized_from_scope(self):
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        task = apply_constraints(dict(data["task"]), {"query": ""})
        self.assertEqual(task["constraints"]["months"], 4)
        self.assertEqual(task["constraints"]["budget"], 0)
        self.assertEqual(task["constraints"]["data_access"], "Solo fuentes públicas")
        self.assertEqual(task["constraint_sources"]["months"], "inferido (alcance)")


class ValidationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_fixture_plan_is_within_declared_months(self):
        task = apply_constraints(dict(self.data["task"]), {"query": ""})
        result = validate_proposal(self.data["draft"], task, self.data["evidence"], [])
        self.assertTrue(result["checks"]["plan_within_months"])
        self.assertEqual(result["checks"]["plan_within_months"], True)

    def test_missing_abstracts_are_critical_and_explicit(self):
        task = apply_constraints(dict(self.data["task"]), {"query": ""})
        evidence = dict(self.data["evidence"])
        evidence["statistics"] = {
            **(evidence.get("statistics") or {}),
            "content": {"documents": 5, "with_abstract": 0, "without_abstract": 5,
                        "content_coverage": 0.0},
        }
        result = validate_proposal(self.data["draft"], task, evidence, [])
        codes = {f["code"] for f in result["findings"]}
        self.assertIn("EVIDENCE_CONTENT_MISSING", codes)
        finding = next(f for f in result["findings"] if f["code"] == "EVIDENCE_CONTENT_MISSING")
        self.assertEqual(finding["severity"], "WARNING")

    def test_partial_abstract_coverage_is_a_warning(self):
        evidence = {
            "documents": [
                {"document_id": "D1", "abstract": "contenido", "title": "A"},
                {"document_id": "D2", "abstract": None, "title": "B"},
            ],
            "statistics": {"content": {"documents": 2, "with_abstract": 1,
                                       "without_abstract": 1, "content_coverage": 0.5}},
        }
        draft = {"alternatives": [], "selected": None}
        result = validate_proposal(draft, {"constraints": {}}, evidence, [])
        self.assertIn("EVIDENCE_CONTENT_PARTIAL", {f["code"] for f in result["findings"]})


if __name__ == "__main__":
    unittest.main()
