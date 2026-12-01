import types
import unittest
from unittest.mock import patch

from src.data_engine import DataEngine
from src.m01 import SessionResult, CloseReason
from src.pipeline import run_pipeline


def _fake_session():
    turn = types.SimpleNamespace(role="assistant", content="ok")
    return SessionResult(CloseReason.LOCAL_CLOSE, 1, 2, (turn,))


def _fake_m01_result():
    task = {
        "research_interest": "analítica de datos para deserción estudiantil",
        "scope": "tesis de 4 meses",
        "unknowns": ["falta dataset"],
        "clarification_questions": [],
        "constraints": {"months": 4, "budget": 0},
        "retrieval_query": "aprendizaje",
    }
    return {
        "task": task,
        "session": _fake_session(),
        "llm_calls": 3,
        "attempts": [{"duration_s": 1.0, "error_type": None, "http_status": 200}],
        "diagnostic": None,
    }


class PipelineTests(unittest.TestCase):
    @patch("src.pipeline.run_m01", return_value=_fake_m01_result())
    def test_end_to_end_offline_produces_run_result(self, _mock):
        result = run_pipeline(
            {"request_id": "R1", "query": "deserción", "career": None, "skills": [], "months": 4, "data_constraints": []},
            config={"corpus_path": "data/documents.csv", "rules_path": None, "client": object()},
        )
        self.assertEqual(result["run_id"], "R1")
        self.assertIn(result["status"], ("SUCCESS", "PARTIAL", "FAILED"))
        self.assertIsNotNone(result["task"])
        self.assertIsNotNone(result["evidence"])
        self.assertIn("documents", result["evidence"])
        self.assertIsNotNone(result["draft"])
        self.assertIn("selected", result["draft"])
        self.assertIsNotNone(result["validation"])
        self.assertIn("status", result["validation"])
        self.assertIsNotNone(result["report"])
        self.assertIn("Informe", result["report"])
        self.assertEqual(result["metrics"]["llm_calls"], 3)
        # six roles participation evidence: task_spec + coordinator/analyst via session
        self.assertEqual(result["draft"].get("dialogue_turns"), 1)
        self.assertEqual(result["status"], "SUCCESS")
        self.assertIn("camel_turn", result)
        self.assertIn("tokens_reported", result)
        self.assertIn("trace_path", result)

    @patch("src.pipeline.run_m01")
    def test_needs_clarification_status(self, mock_run):
        res = _fake_m01_result()
        res["task"]["clarification_questions"] = ["¿Cuál es el dataset?"]
        res["session"] = None
        mock_run.return_value = res
        result = run_pipeline(
            {"request_id": "R3", "query": "deserción", "career": None, "skills": [], "months": 4, "data_constraints": []},
            config={"corpus_path": "data/documents.csv", "client": object()},
        )
        self.assertEqual(result["status"], "NEEDS_CLARIFICATION")

    def test_no_client_partial(self):
        result = run_pipeline(
            {"request_id": "R2", "query": "zxqvjunknownword", "career": None, "skills": [], "months": None, "data_constraints": []},
            config={"corpus_path": "data/documents.csv"},
        )
        self.assertEqual(result["status"], "PARTIAL")
        self.assertIsNone(result["task"])
        self.assertIn("documents", result["evidence"])


if __name__ == "__main__":
    unittest.main()
