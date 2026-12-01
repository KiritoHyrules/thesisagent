import types
import unittest
from unittest.mock import patch

from src.m01 import SessionResult, CloseReason
from src.pipeline import run_pipeline


def _fake_session():
    turn = types.SimpleNamespace(role="assistant", content="ok")
    return SessionResult(CloseReason.LOCAL_CLOSE, 1, 2, (turn,))


def _fake_task():
    return {
        "research_interest": "r",
        "scope": "s",
        "unknowns": [],
        "clarification_questions": [],
        "constraints": {"months": 4},
        "retrieval_query": "aprendizaje",
    }


def _fake_dialogue_result():
    return {
        "task": _fake_task(),
        "session": _fake_session(),
        "llm_calls": 3,
        "attempts": [],
        "diagnostic": None,
        "turn_records": [{"valid": False, "role": "analyst", "sequence": 1, "status": "repeated"}],
    }


class PipelineTests(unittest.TestCase):
    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_end_to_end_offline_produces_run_result(self, _spec, _diag):
        result = run_pipeline(
            {"request_id": "R1", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
            config={"corpus_path": "data/documents.csv", "rules_path": None, "client": object(), "results_dir": None},
        )
        self.assertEqual(result["status"], "SUCCESS")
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
        self.assertIn("camel_turn", result)
        self.assertIsNone(result["tokens_reported"])
        self.assertIn("trace_path", result)

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_trace_jsonl_events(self, _spec, _diag):
        import os, tempfile, json
        with tempfile.TemporaryDirectory() as td:
            result = run_pipeline(
                {"request_id": "RTR", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
                config={"corpus_path": "data/documents.csv", "client": object(), "results_dir": td},
            )
            self.assertIsNotNone(result["trace_path"])
            self.assertTrue(os.path.exists(result["trace_path"]))
            events = []
            with open(result["trace_path"], encoding="utf-8") as f:
                for line in f:
                    events.append(json.loads(line))
            names = [e["event_type"] for e in events]
            self.assertIn("task_spec", names)
            self.assertIn("evidence", names)
            self.assertIn("validation.initial", names)
            self.assertIn("camel.turn", names)
            self.assertIn("validation.final", names)
            self.assertIn("run.end", names)

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    @patch("src.pipeline.validate_proposal")
    def test_v02_compatibility(self, mock_validate, _spec, _diag):
        import os, tempfile, json
        from src.evaluation import compute_correction_metrics
        mock_validate.side_effect = [
            {"status": "REVISE", "findings": [{"code": "X", "severity": "CRITICAL", "field": "f"}]},
            {"status": "PASS", "findings": []},
        ]
        with tempfile.TemporaryDirectory() as td:
            result = run_pipeline(
                {"request_id": "COMP", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
                config={"corpus_path": "data/documents.csv", "client": object(), "results_dir": td},
            )
            events = []
            with open(result["trace_path"], encoding="utf-8") as f:
                for line in f:
                    events.append(json.loads(line))
            from src.evaluation import compute_protocol_metrics
            proto = compute_protocol_metrics(events, system="I1")
            corr = compute_correction_metrics(events, system="I1")
            self.assertLess(proto.get("protocol_validity", 1), 1)
            self.assertEqual(corr.get("correction_rate"), 1)

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_needs_clarification_status(self, _spec, _diag):
        task = _fake_task()
        task["clarification_questions"] = ["¿Cuál es el dataset?"]
        _spec.return_value = (task, None)
        _diag.return_value = {"task": task, "session": None, "llm_calls": 0, "attempts": [], "diagnostic": None}
        result = run_pipeline(
            {"request_id": "R3", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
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
