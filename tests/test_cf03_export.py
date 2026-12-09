"""CF-03.7: the monolithic distribution is generated from the modular source (R14/R08)."""

import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(
    os.environ.get("THESISAGENT_MONOLITH_SUITE") == "1",
    "Do not regenerate the monolith from inside the monolithic suite",
)
class MonolithExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts.verify_monolith import build_and_verify

        cls.temp = tempfile.TemporaryDirectory()
        cls.summary = build_and_verify(ROOT, Path(cls.temp.name))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_generated_file_does_not_import_src(self):
        self.assertFalse(self.summary["imports_src"])
        text = Path(self.summary["main"]).read_text(encoding="utf-8")
        offenders = [
            line.strip()
            for line in text.splitlines()
            if line.strip().startswith(("import src", "from src"))
        ]
        self.assertEqual(offenders, [])

    def test_every_modular_module_is_admitted(self):
        expected = {
            "agents", "data_engine", "request_adapter", "research_lines", "identifiers", "constraints", "validation",
            "evaluation", "m01", "m02_evidence", "grounding_agent", "pipeline", "m03",
            "operation", "session_store", "local_explore", "run_service",
            "ui_theme", "ui_charts", "gui", "main",
        }
        self.assertEqual(set(self.summary["admitted_modules"]), expected)

    def test_ranking_and_corpus_parity_hold(self):
        self.assertEqual(self.summary["corpus_version"],
                         "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba")
        for query, parity in self.summary["parity"].items():
            with self.subTest(query=query):
                self.assertTrue(parity["same_ids"])
                self.assertTrue(parity["same_scores"])

    def test_generation_is_repeatable_for_the_same_commit(self):
        from scripts.verify_monolith import build_and_verify

        with tempfile.TemporaryDirectory() as td:
            again = build_and_verify(ROOT, Path(td))
        self.assertEqual(again["sha256"], self.summary["sha256"])

    def test_import_does_not_open_a_client(self):
        from unittest.mock import patch

        from scripts.verify_monolith import build_and_verify

        with tempfile.TemporaryDirectory() as td, patch(
            "openai.OpenAI", side_effect=AssertionError("import must not create a client")
        ):
            summary = build_and_verify(ROOT, Path(td))
        self.assertFalse(summary["imports_src"])


if __name__ == "__main__":
    unittest.main()
