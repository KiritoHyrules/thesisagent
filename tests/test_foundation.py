"""Smoke test de fundación, NO prueba el sistema ni el LLM."""
import csv, json, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class FoundationTests(unittest.TestCase):
    def test_contract_headers(self):
        for name, field in [("documents.csv","document_id"),("sample_documents.csv","document_id"),("research_lines.csv","line_id")]:
            with (ROOT/"data"/name).open(encoding="utf-8",newline="") as f:
                self.assertEqual(next(csv.reader(f))[0],field)
    def test_fixture_and_config(self):
        request=json.loads((ROOT/"tests/fixtures/request.json").read_text(encoding="utf-8"))
        self.assertIn("query",request)
        cfg=json.loads((ROOT/"config/project.json").read_text(encoding="utf-8"))
        self.assertGreater(cfg["max_calls"],0)
        self.assertTrue((ROOT/cfg["corpus_path"]).exists())
    def test_quality_and_issue_templates(self):
        with (ROOT/"docs/ISSUES.csv").open(encoding="utf-8",newline="") as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),17)
        self.assertEqual({r["id"] for r in rows if r["initial_status"]=="Ready"},{"A01","D01","A02"})
        with (ROOT/"results/qa/gates.csv").open(encoding="utf-8",newline="") as f:
            gates=list(csv.DictReader(f))
        self.assertEqual({r["gate"] for r in gates},{"Q1","Q2","Q3","Q4","Q5","Q6"})
    def test_local_only(self):
        # v1.6 supersedes the historical "no notebook" assertion: the analytical
        # notebook is now a required academic deliverable separate from the product.
        self.assertTrue((ROOT/"notebooks"/"ThesisAgent_Analitica_CRISP_MLQ.ipynb").is_file())
        cfg=json.loads((ROOT/"config/project.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["environment"],"local_python")
    def test_required_files(self):
        for f in ["README.md","docs/PLAN_OPERATIVO.md","requirements.txt","main.py","docs/GUIA_GIT.md","docs/CONTROL_CALIDAD.md","docs/DEMO_LOCAL.md"]:
            self.assertTrue((ROOT/f).is_file(),f)
