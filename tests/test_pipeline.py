import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
import types
import unittest
from unittest.mock import patch

from src import evaluation as ev
from src.m01 import CloseReason, SessionResult
from src.m03 import run_with_budget
from src.pipeline import run_pipeline

ROOT = Path(__file__).resolve().parents[1]


class _StdlibCorpusEngine:
    """Read-only corpus retriever over real data/documents.csv when sklearn is absent."""

    def __init__(self, path: str | Path):
        self._index, self.corpus_version = ev.load_corpus_index(path)

    def get_document(self, document_id: str):
        rec = self._index.get(document_id)
        return dict(rec) if rec is not None else None

    def retrieve(self, query: str, k: int = 5) -> list[dict]:
        tokens = {t for t in re.findall(r"[a-z0-9]{3,}", ev._normalize_text(query)) if len(t) >= 3}
        if not tokens:
            return []
        hits = []
        for doc_id, row in self._index.items():
            hay = ev._normalize_text(f"{row.get('title', '')} {row.get('abstract', '')} {row.get('keywords', '')}")
            doc_tokens = set(re.findall(r"[a-z0-9]{3,}", hay))
            overlap = tokens & doc_tokens
            if overlap:
                hits.append((len(overlap) / float(len(tokens) + 1), doc_id, row))
        hits.sort(key=lambda x: (-x[0], x[1]))
        return [
            {
                "document_id": doc_id,
                "title": row["title"],
                "year": int(row["year"]) if row.get("year", "").isdigit() else None,
                "abstract": row.get("abstract") or None,
                "url": row["url"],
                "score": round(min(1.0, score), 6),
            }
            for score, doc_id, row in hits[:k]
        ]

    def corpus_stats(self) -> dict:
        return {"document_count": len(self._index), "corpus_version": self.corpus_version}

    def topic_stats(self, query: str) -> dict:
        matched = self.retrieve(query, k=len(self._index))
        return {"query": query, "matched_count": len(matched), "denominator": len(self._index)}


def _build_corpus_engine():
    corpus = ROOT / "data" / "documents.csv"
    if importlib.util.find_spec("sklearn") is not None:
        from src.data_engine import DataEngine

        return DataEngine(str(corpus))
    return _StdlibCorpusEngine(corpus)


def _fake_session():
    turn = types.SimpleNamespace(role="analyst", content="Solution: Evidencia verificada en el corpus.\nNext request.")
    return SessionResult(CloseReason.LOCAL_CLOSE, 1, 2, (turn,))


def _fake_task():
    return {
        "research_interest": "Predicción de deserción estudiantil universitaria",
        "scope": "Ingeniería de Sistemas con datos públicos abiertos",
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
        "turn_records": [
            {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed"},
            {"valid": False, "role": "analyst", "sequence": 2, "status": "repeated"},
        ],
    }


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = _build_corpus_engine()

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_end_to_end_offline_produces_run_result(self, _spec, _diag):
        result = run_pipeline(
            {"request_id": "R1", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
            config={
                "data_engine": self.engine,
                "rules_path": None,
                "client": object(),
                "results_dir": None,
            },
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
        with tempfile.TemporaryDirectory() as td:
            result = run_pipeline(
                {"request_id": "RTR", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
                config={"data_engine": self.engine, "client": object(), "results_dir": td},
            )
            self.assertIsNotNone(result["trace_path"])
            self.assertTrue(os.path.exists(result["trace_path"]))
            with open(result["trace_path"], encoding="utf-8") as f:
                events = [json.loads(line) for line in f]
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
        mock_validate.side_effect = [
            {"status": "REVISE", "findings": [{"code": "X", "severity": "CRITICAL", "field": "f"}]},
            {"status": "PASS", "findings": []},
        ]
        with tempfile.TemporaryDirectory() as td:
            result = run_pipeline(
                {"request_id": "COMP", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
                config={"data_engine": self.engine, "client": object(), "results_dir": td},
            )
            with open(result["trace_path"], encoding="utf-8") as f:
                events = [json.loads(line) for line in f]
            proto = ev.compute_protocol_metrics(events, system="B")
            corr = ev.compute_correction_metrics(events, system="B")
            self.assertEqual(proto.get("protocol_validity"), 0.5)
            self.assertEqual(corr.get("correction_rate"), 1.0)

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_needs_clarification_status(self, _spec, _diag):
        task = _fake_task()
        task["clarification_questions"] = ["¿Cuál es el dataset?"]
        _spec.return_value = (task, None)
        _diag.return_value = {"task": task, "session": None, "llm_calls": 0, "attempts": [], "diagnostic": None}
        result = run_pipeline(
            {"request_id": "R3", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
            config={"data_engine": self.engine, "client": object(), "results_dir": None},
        )
        self.assertEqual(result["status"], "NEEDS_CLARIFICATION")

    def test_no_client_partial(self):
        result = run_pipeline(
            {"request_id": "R2", "query": "zxqvjunknownword", "career": None, "skills": [], "months": None, "data_constraints": []},
            config={"data_engine": self.engine, "results_dir": None},
        )
        self.assertEqual(result["status"], "PARTIAL")
        self.assertIsNone(result["task"])
        self.assertIn("documents", result["evidence"])

    def test_integrated_dev01_m02_m03_v01_v02_offline_flow(self):
        """Full offline integration over real DEV01, real V01 rules, real corpus, M02+M03 and V02 scoring."""
        dev_cases = ev.load_cases(ROOT / "evaluation" / "cases_dev.csv", expected_split="dev")
        dev01 = next(c for c in dev_cases if c["case_id"] == "DEV01")
        request = ev.case_to_request(dev01)
        request["months"] = 4

        dev_task = {
            "request_id": "DEV01",
            "research_interest": "Predicción de deserción estudiantil universitaria con analítica de datos e IA",
            "scope": "Ingeniería de Sistemas usando Python, pandas y datos públicos abiertos en 4 meses",
            "unknowns": [],
            "clarification_questions": [],
            "constraints": {"months": 4, "data_access": ["datos públicos abiertos"], "budget": "S/0"},
            "retrieval_query": "aprendizaje automatico datos prediccion",
        }
        dev_dialogue = {
            "task": dev_task,
            "session": SessionResult(
                CloseReason.LOCAL_CLOSE,
                1,
                3,
                (
                    types.SimpleNamespace(role="coordinator", content="Instruction: Proponer diseño con evidencia.\nInput: corpus."),
                    types.SimpleNamespace(role="analyst", content="Solution: Propuesta reproducible con validación cruzada.\nNext request."),
                    types.SimpleNamespace(role="coordinator", content="<CAMEL_TASK_DONE>"),
                ),
            ),
            "llm_calls": 4,
            "attempts": [{"duration_s": 0.1, "error_type": None, "http_status": 200}],
            "diagnostic": None,
            "turn_records": [
                {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed"},
                {"valid": True, "role": "analyst", "sequence": 2, "status": "completed"},
                {"valid": True, "role": "coordinator", "sequence": 3, "status": "completed"},
            ],
        }

        with (
            tempfile.TemporaryDirectory() as td,
            patch("src.pipeline.specify_task", return_value=(dev_task, None)),
            patch("src.pipeline.run_dialogue", return_value=dev_dialogue),
        ):
            res = run_with_budget(
                request,
                config={
                    "data_engine": self.engine,
                    "rules_path": str(ROOT / "data" / "grounding_rules.json"),
                    "client": object(),
                    "results_dir": td,
                    "max_calls": 18,
                    "max_seconds": 180,
                    "max_pairs": 3,
                },
            )
            self.assertEqual(res["status"], "SUCCESS")
            self.assertEqual(res["validation"]["status"], "PASS")
            self.assertEqual(res["telemetry"]["terminated_by"], "completed")
            self.assertGreater(len(res["evidence"]["documents"]), 0)
            self.assertGreater(len(res["evidence"]["grounding_hints"]), 0)
            self.assertTrue(Path(res["trace_path"]).is_file())

            # Score using V02 post-hoc evaluator (same path as Arm B in run_ab_evaluation)
            rules = ev.load_rules(ROOT / "data" / "grounding_rules.json")
            score_rows, ph_val = ev.extract_auto_score_rows(
                res,
                case_id="DEV01",
                system="B",
                repeat_id=1,
                category="normal",
                rules=rules,
                data_engine=self.engine,
            )
            self.assertEqual(ph_val["status"], "PASS")
            by_metric = {r["metric"]: r["value"] for r in score_rows}
            self.assertEqual(by_metric["task_success"], "1")
            self.assertEqual(float(by_metric["biblio_validity"]), 1.0)
            self.assertEqual(float(by_metric["protocol_validity"]), 1.0)
            self.assertEqual(by_metric["llm_calls"], "4")
            self.assertGreaterEqual(float(by_metric["completeness"]), 0.8)

            blind_items, key_map = ev.create_blind_review_pack(
                [
                    {
                        "case_id": "DEV01",
                        "system": "B",
                        "repeat_id": 1,
                        "category": "normal",
                        "query": dev01["query"],
                        "run_result": res,
                    }
                ],
                seed=20261201,
            )
            self.assertEqual(len(blind_items), 1)
            self.assertEqual(key_map[blind_items[0]["blind_id"]]["system"], "B")


if __name__ == "__main__":
    unittest.main()
