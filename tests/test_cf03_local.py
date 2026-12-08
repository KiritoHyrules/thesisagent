"""CF-03.6: local exploration without any provider, and migration guardrails."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from openai import OpenAI

from src.data_engine import DataEngine
from src.local_explore import LOCAL_LABEL, explore, export_markdown
from src.request_adapter import RequestValidationError, build_request
from src.run_service import execute_local

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "documents.csv"


class ExploreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = DataEngine(str(CORPUS))

    def test_local_exploration_reuses_the_real_ranking_and_statistics(self):
        result = explore("aprendizaje", engine=self.engine)
        documents = self.engine.retrieve("aprendizaje", k=5)
        self.assertEqual(result["mode"], "local_retrieval")
        self.assertEqual(result["label"], LOCAL_LABEL)
        self.assertEqual([d["document_id"] for d in result["documents"]],
                         [d["document_id"] for d in documents])
        self.assertEqual([d["score"] for d in result["documents"]],
                         [d["score"] for d in documents])
        for doc in result["documents"]:
            self.assertIn("abstract_available", doc)
        self.assertEqual(result["statistics"]["topic"], self.engine.topic_stats("aprendizaje"))
        self.assertEqual(result["corpus_version"], self.engine.corpus_version)
        self.assertIsNone(result["draft"]["selected"])
        self.assertIsNone(result["validation"])
        self.assertEqual((result["sessions"], result["llm_calls"]), (0, 0))

    def test_out_of_vocabulary_query_is_honest(self):
        result = explore("zxqvjunknownword", engine=self.engine)
        self.assertEqual(result["documents"], [])
        self.assertTrue(any("Sin coincidencias" in item for item in result["limitations"]))
        self.assertIn("Sin coincidencias", export_markdown(result))

    def test_exploration_never_creates_a_client_or_network_connection(self):
        with patch("openai.OpenAI", side_effect=AssertionError("no client")), patch(
            "httpx.Client", side_effect=AssertionError("no network")
        ):
            result = explore("aprendizaje", engine=self.engine)
        self.assertTrue(result["documents"])

    def test_export_is_labeled_and_not_a_validated_proposal(self):
        report = export_markdown(explore("aprendizaje", engine=self.engine))
        self.assertIn("Antecedentes documentales (sin IA generativa)", report)
        self.assertIn(LOCAL_LABEL, report)
        self.assertIn("No es una propuesta de tesis", report)
        self.assertNotIn("Estado: SUCCESS", report)
        self.assertNotIn("Dictamen PASS", report)

    def test_query_validation(self):
        for bad in ("", "   ", "好" * 8000):
            with self.subTest(bad=bad[:10]), self.assertRaises(RequestValidationError):
                explore(bad, engine=self.engine)


class PersistedLocalTests(unittest.TestCase):
    def test_two_explorations_are_persisted_separately(self):
        with tempfile.TemporaryDirectory() as td:
            first = execute_local(build_request("aprendizaje", request_id="LOCAL_A"), results_root=td)
            second = execute_local(build_request("aprendizaje", request_id="LOCAL_B"), results_root=td)
            self.assertTrue(first["storage"]["ok"], first["storage"])
            self.assertNotEqual(first["storage"]["run_dir"], second["storage"]["run_dir"])
            for result in (first, second):
                run_dir = Path(result["storage"]["run_dir"])
                self.assertTrue((run_dir / "exploration.json").is_file())
                self.assertTrue((run_dir / "antecedentes.md").is_file())
                self.assertIn("Antecedentes documentales", (run_dir / "antecedentes.md").read_text(encoding="utf-8"))
            payload = json.loads((Path(first["storage"]["run_dir"]) / "exploration.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["mode"], "local_retrieval")
            self.assertEqual(payload["request_id"], "LOCAL_A")


class MigrationGuardTests(unittest.TestCase):
    def test_candidate_model_is_rejected_without_http(self):
        from src.pipeline import run_pipeline

        now = [0.0]
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(200, json={"choices": []})

        with httpx.Client(transport=httpx.MockTransport(handler)) as http:
            client = OpenAI(api_key="synthetic", base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                            http_client=http, max_retries=0)
            result = run_pipeline(
                {"request_id": "MIGRATION", "query": "analítica"},
                config={"client": client, "results_dir": None, "model": "gemini-3.5-flash-lite"},
            )
        self.assertEqual(calls, [])
        self.assertEqual(result["status"], "PARTIAL")

    def test_project_config_and_corpus_identity_are_unchanged(self):
        import hashlib

        config = json.loads((ROOT / "config" / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(config["model"], "gemini-3.1-flash-lite")
        self.assertEqual(config["status"], "RATIFIED_A03")
        digest = hashlib.sha256((ROOT / "data" / "documents.csv").read_bytes()).hexdigest()
        self.assertEqual(digest, "ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba")


if __name__ == "__main__":
    unittest.main()
