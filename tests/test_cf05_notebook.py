"""CF-05: real analytical notebook structure, coverage and clean-bundle integrity."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "ThesisAgent_Analitica_CRISP_MLQ.ipynb"
EXPECTED_HASH = "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba"


def load_notebook():
    import nbformat

    return nbformat.read(NOTEBOOK, as_version=4)


def all_text(notebook) -> str:
    return "\n".join(cell.source for cell in notebook.cells)


def outputs_text(notebook) -> str:
    chunks = []
    for cell in notebook.cells:
        if cell.cell_type != "code":
            continue
        for output in cell.outputs:
            if output.get("output_type") == "stream":
                chunks.append(output.get("text", ""))
            data = output.get("data") or {}
            if "text/plain" in data:
                chunks.append(str(data["text/plain"]))
    return "\n".join(chunks)


class NotebookStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nb = load_notebook()
        cls.source = all_text(cls.nb)
        cls.outputs = outputs_text(cls.nb)

    def test_nbformat_and_all_29_blocks_are_present(self):
        import nbformat

        nbformat.validate(self.nb)
        missing = [f"NB{index:02d}" for index in range(29) if f"NB{index:02d}" not in self.source]
        self.assertEqual(missing, [])
        code_cells = [cell for cell in self.nb.cells if cell.cell_type == "code"]
        self.assertGreaterEqual(len(code_cells), 20)

    def test_all_18_visualization_groups_are_implemented(self):
        missing = [f"VIS{index:02d}" for index in range(1, 19) if f"VIS{index:02d}" not in self.source]
        self.assertEqual(missing, [])

    def test_notebook_was_executed_without_output_errors(self):
        code_cells = [cell for cell in self.nb.cells if cell.cell_type == "code"]
        self.assertTrue(all(cell.execution_count for cell in code_cells))
        errors = [
            output
            for cell in code_cells
            for output in cell.outputs
            if output.get("output_type") == "error"
        ]
        self.assertEqual(errors, [])
        images = sum(
            1
            for cell in code_cells
            for output in cell.outputs
            if "image/png" in (output.get("data") or {})
        )
        self.assertGreaterEqual(images, 10)

    def test_outputs_contain_real_calculated_evidence(self):
        self.assertIn("119", self.outputs)
        self.assertIn("73", self.outputs)
        self.assertIn("IDs iguales: True", self.outputs)
        self.assertIn("0.0", self.outputs)
        self.assertIn("Modo: live", self.outputs)  # V03 aggregate read, not re-run

    def test_no_secrets_holdout_or_live_calls_in_notebook(self):
        forbidden = ("LLM_API_KEY", "api_key=", "cases_holdout", "holdout.csv", "holdout/", "sk-proj", "AIza")
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, self.source)
        self.assertIn(EXPECTED_HASH, self.source)
        self.assertNotIn("run_pipeline(request, config={\"client\": client})", self.source)

    def test_integration_evidence_is_reproduced_and_not_presented_as_live(self):
        evidence = json.loads(
            (ROOT / "results" / "integration" / "integration_evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(evidence["mode"], "offline_test")
        self.assertEqual(evidence["g2"]["status"], "pending")
        self.assertTrue(all(item["result"] == "PASS" for item in evidence["tests"]))
        self.assertIn("offline_test", self.source)
        self.assertIn("integration_evidence.json", self.source)
        self.assertIn("live_authorized", self.source)
        self.assertNotIn("diálogo real verificado", self.source.lower())

    def test_notebook_does_not_import_gui_or_call_gemini(self):
        self.assertNotIn("import src.gui", self.source)
        self.assertNotIn("from src.gui", self.source)
        self.assertNotIn("generateContent", self.source)


class BundleTests(unittest.TestCase):
    def test_bundle_is_allowlisted_and_has_no_forbidden_entries(self):
        from scripts.build_colab_bundle import build

        with tempfile.TemporaryDirectory() as td:
            report = build(Path(td) / "ThesisAgent_Colab.zip")
            self.assertGreater(report["files"], 20)
            with zipfile.ZipFile(report["path"]) as bundle:
                names = [member.filename for member in bundle.infolist()]
        self.assertTrue(any("notebooks/ThesisAgent_Analitica_CRISP_MLQ.ipynb" in n for n in names))
        self.assertTrue(any("data/documents.csv" in n for n in names))
        for name in names:
            parts = Path(name).parts
            self.assertNotIn("..", parts)
            self.assertFalse(Path(name).is_absolute())
            self.assertFalse({"holdout", ".git", ".venv", "private"} & set(parts))
            self.assertNotIn(".env", name)

    def test_report_has_hash(self):
        from scripts.build_colab_bundle import build

        with tempfile.TemporaryDirectory() as td:
            report = build(Path(td) / "ThesisAgent_Colab.zip")
        self.assertEqual(len(report["sha256"]), 64)
        self.assertGreater(report["bytes"], 0)


if __name__ == "__main__":
    unittest.main()
