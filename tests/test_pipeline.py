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
from src.pipeline import (
    M02_ALL_ROLES,
    M02_FUNCTIONAL_ROLES,
    _corrective_brief,
    _generate_report,
    run_pipeline,
)

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_TRACE_KEYS = frozenset(
    {
        "run_id",
        "seq",
        "stage",
        "session_id",
        "sender",
        "receiver",
        "event_type",
        "summary",
        "status",
        "elapsed_ms",
    }
)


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


def _sample_proposal_payload(ref_ids: list[str] | None = None) -> dict:
    refs = list(ref_ids or ["D15f9b83c20e9985d", "D622b1aae890b9e98"])
    return {
        "status_hint": "PROPOSAL",
        "alternatives": [
            {
                "title": "Modelado supervisado interpretable sobre registros académicos abiertos",
                "rationale": "Aprovecha modelos tabulares ligeros documentados en el corpus sin requerir GPU.",
                "reference_ids": refs,
            }
        ],
        "selected": {
            "title": "Predicción temprana de deserción estudiantil con aprendizaje supervisado en datos abiertos",
            "question": (
                "¿En qué medida un modelo supervisado interpretable entrenado sobre registros académicos "
                "públicos permite predecir tempranamente la deserción estudiantil universitaria?"
            ),
            "objective": (
                "Diseñar y validar un flujo reproducible de clasificación supervisada sobre datos públicos "
                "abiertos para estimar riesgo de deserción estudiantil dentro de un horizonte de 4 meses."
            ),
            "methodology": (
                "Enfoque cuantitativo experimental con preparación tabular en Python y pandas, comparación "
                "de regresión logística y árboles potenciados en CPU mediante validación cruzada estratificada."
            ),
            "data_requirements": (
                "Conjuntos de datos públicos abiertos y anonimizados de educación superior con licencia abierta "
                "verificada; no se emplean registros privados sin autorización."
            ),
            "evaluation_metrics": ["F1-score macro", "ROC-AUC", "Recall de clase positiva"],
            "plan": [
                {"activity": "Revisión documental y curaduría de datos públicos abiertos", "start_week": 1, "end_week": 4},
                {"activity": "Ingeniería de variables y entrenamiento supervisado en CPU", "start_week": 5, "end_week": 10},
                {"activity": "Validación cruzada, análisis de errores y redacción del informe", "start_week": 11, "end_week": 16},
            ],
            "reference_ids": refs,
            "limitations": [
                "Asistencia preliminar sujeta a revisión y aprobación del asesor humano institucional.",
                "Los resultados dependen de la representatividad del dataset público seleccionado.",
            ],
            "assumptions": [
                "Disponibilidad continua de datasets públicos abiertos y ejecución local en CPU con presupuesto S/0."
            ],
        },
    }


def _analyst_proposal_turn(payload: dict | None = None):
    body = json.dumps(payload if payload is not None else _sample_proposal_payload(), ensure_ascii=False)
    return types.SimpleNamespace(role="analyst", content=f"Solution: {body}\nNext request.")


def _fake_session():
    coord = types.SimpleNamespace(
        role="coordinator",
        content="Instruction: Formular DraftProposal estructurada con evidencia del corpus.\nInput: corpus recuperado.",
    )
    # This ID is in the real top five for the fixture query "aprendizaje".
    analyst = _analyst_proposal_turn(_sample_proposal_payload(["D15f9b83c20e9985d"]))
    done = types.SimpleNamespace(role="coordinator", content="<CAMEL_TASK_DONE>")
    return SessionResult(CloseReason.LOCAL_CLOSE, 1, 3, (coord, analyst, done))


def _fake_task():
    return {
        "research_interest": "Predicción de deserción estudiantil universitaria",
        "scope": "Ingeniería de Sistemas con datos públicos abiertos",
        "unknowns": [],
        "clarification_questions": [],
        "constraints": {"months": 4},
        "retrieval_query": "aprendizaje",
    }


def _fake_dialogue_result(session_id="S1"):
    return {
        "task": _fake_task(),
        "session": _fake_session(),
        "session_id": session_id,
        "llm_calls": 3,
        "attempts": [],
        "diagnostic": None,
        "turn_records": [
            {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed", "session_id": session_id},
            {"valid": True, "role": "analyst", "sequence": 2, "status": "completed", "session_id": session_id},
            {"valid": True, "role": "coordinator", "sequence": 3, "status": "local_close", "session_id": session_id},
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
        self.assertIsInstance(result["draft"]["selected"], dict)
        self.assertEqual(
            result["draft"]["selected"]["evaluation_metrics"],
            ["F1-score macro", "ROC-AUC", "Recall de clase positiva"],
        )
        self.assertEqual(len(result["draft"]["selected"]["plan"]), 3)
        self.assertIsNotNone(result["validation"])
        self.assertEqual(result["validation"]["status"], "PASS")
        self.assertIsNotNone(result["report"])
        self.assertIn("Informe", result["report"])
        self.assertEqual(result["metrics"]["llm_calls"], 3)
        self.assertEqual(result["metrics"]["sessions"], 1)
        self.assertIn("camel_turn", result)
        self.assertIsNone(result["tokens_reported"])
        self.assertIn("trace_path", result)

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_trace_jsonl_events_have_full_a03_contract_and_session_ids(self, _spec, _diag):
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
            for expected in (
                "task_spec",
                "grounding.preventive",
                "evidence",
                "camel.turn",
                "validation.initial",
                "validation.final",
                "report.generated",
                "control.final",
                "run.end",
            ):
                self.assertIn(expected, names)

            # Verify every single event complies with §5.3 / A03 schema and monotonic seq
            self.assertEqual([e["seq"] for e in events], list(range(1, len(events) + 1)))
            for evt in events:
                self.assertTrue(REQUIRED_TRACE_KEYS.issubset(evt.keys()), f"Missing keys in {evt}")
                self.assertEqual(evt["run_id"], "RTR")
                self.assertIsInstance(evt["elapsed_ms"], int)
                self.assertGreaterEqual(evt["elapsed_ms"], 0)

            turn_events = [e for e in events if e["event_type"] == "camel.turn"]
            self.assertEqual(len(turn_events), 3)
            self.assertTrue(all(e["session_id"] == "S1" for e in turn_events))

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_m02_six_roles_and_proxy_observable_in_artifacts_and_trace(self, _spec, _diag):
        with tempfile.TemporaryDirectory() as td:
            result = run_pipeline(
                {"request_id": "ROLES_OK", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "client": object(), "results_dir": td},
            )
            self.assertEqual(result["status"], "SUCCESS")
            self.assertIn("roles", result)
            self.assertIn("role_exchanges", result)
            self.assertEqual(set(result["roles"].keys()), set(M02_ALL_ROLES))
            self.assertEqual(len(M02_FUNCTIONAL_ROLES), 6)

            for role_name in M02_ALL_ROLES:
                role_meta = result["roles"][role_name]
                self.assertFalse(role_meta["code_execution_config"])
                self.assertTrue(role_meta["active"], f"Expected M02 role {role_name} to have observable activity")

            with open(result["trace_path"], encoding="utf-8") as f:
                events = [json.loads(line) for line in f]
            observed_actors = {e["sender"] for e in events} | {e["receiver"] for e in events}
            for role_name in M02_ALL_ROLES:
                self.assertIn(role_name, observed_actors, f"Missing role {role_name} in trace.jsonl")

            # Verify final Python integrity check K catches unauthorized report citations
            tampered = run_pipeline(
                {"request_id": "ROLES_TAMPER", "query": "aprendizaje", "months": 4},
                config={
                    "data_engine": self.engine,
                    "client": object(),
                    "results_dir": td,
                    "report_mutator": lambda rep: rep + "\nCita no autorizada: D99999999deadbeef\n",
                },
            )
            self.assertEqual(tampered["status"], "PARTIAL")
            self.assertEqual(tampered["metrics"]["close_reason"], "report_integrity_failed")
            self.assertIn("Estado: PARTIAL", tampered["report"])
            self.assertNotIn("Estado: SUCCESS", tampered["report"])
            with open(tampered["trace_path"], encoding="utf-8") as f:
                tampered_events = [json.loads(line) for line in f]
            run_end = [e for e in tampered_events if e["event_type"] == "run.end"][0]
            control = [e for e in tampered_events if e["event_type"] == "control.final"][0]
            self.assertEqual(run_end["status"], "PARTIAL")
            self.assertEqual(control["status"], "FAILED")

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    def test_success_status_is_consistent_between_json_report_and_trace(self, _spec, _diag):
        with tempfile.TemporaryDirectory() as td:
            result = run_pipeline(
                {"request_id": "CONSISTENT", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "client": object(), "results_dir": td},
            )
            events = [json.loads(line) for line in Path(result["trace_path"]).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["metrics"]["close_reason"], "completed")
        self.assertIn("Estado: SUCCESS", result["report"])
        run_end = [e for e in events if e["event_type"] == "run.end"][0]
        control = [e for e in events if e["event_type"] == "control.final"][0]
        self.assertEqual(run_end["status"], "SUCCESS")
        self.assertEqual(control["status"], "PASS")
        self.assertEqual(control["integrity_status"], "PASS")

    @patch("src.pipeline.run_dialogue", return_value=_fake_dialogue_result())
    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    @patch("src.evaluation.verify_report_integrity", side_effect=RuntimeError("K unavailable"))
    def test_k_verifier_unavailable_never_returns_success(self, _verify, _spec, _diag):
        with tempfile.TemporaryDirectory() as td:
            result = run_pipeline(
                {"request_id": "K_DOWN", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "client": object(), "results_dir": td},
            )
            events = [json.loads(line) for line in Path(result["trace_path"]).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["metrics"]["close_reason"], "report_integrity_unavailable")
        self.assertIn("versión mínima", result["report"])
        self.assertNotIn("Estado: SUCCESS", result["report"])
        control = [e for e in events if e["event_type"] == "control.final"][0]
        run_end = [e for e in events if e["event_type"] == "run.end"][0]
        self.assertEqual(control["status"], "FAILED")
        self.assertEqual(control["integrity_status"], "integrity_unavailable")
        self.assertTrue(control["published_minimal_report"])
        self.assertEqual(run_end["status"], "PARTIAL")
        self.assertEqual(run_end["close_reason"], "report_integrity_unavailable")

    def test_closed_dialogue_without_elaborated_proposal_never_returns_success_or_pass(self):
        rules_path = str(ROOT / "data" / "grounding_rules.json")

        # Case A: Analyst explicitly states no proposal or schedule was elaborated, and Coordinator closes cleanly
        no_proposal_session = SessionResult(
            CloseReason.LOCAL_CLOSE,
            1,
            3,
            (
                types.SimpleNamespace(
                    role="coordinator",
                    content="Instruction: Analizar el corpus disponible.\nInput: documentos recuperados.",
                ),
                types.SimpleNamespace(
                    role="analyst",
                    content=(
                        "Solution: Revisé los antecedentes disponibles en el corpus, pero no elaboré una propuesta "
                        "metodológica ni un cronograma de actividades.\nNext request."
                    ),
                ),
                types.SimpleNamespace(role="coordinator", content="<CAMEL_TASK_DONE>"),
            ),
        )

        def fake_no_proposal_dialogue(request, task, evidence, *, session_id="S1", **kwargs):
            return {
                "task": task,
                "session": no_proposal_session,
                "session_id": session_id,
                "llm_calls": 3 if session_id == "S1" else 6,
                "attempts": [],
                "diagnostic": None,
                "turn_records": [
                    {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed", "session_id": session_id},
                    {"valid": True, "role": "analyst", "sequence": 2, "status": "completed", "session_id": session_id},
                    {"valid": True, "role": "coordinator", "sequence": 3, "status": "completed", "session_id": session_id},
                ],
            }

        with (
            tempfile.TemporaryDirectory() as td,
            patch("src.pipeline.specify_task", return_value=(_fake_task(), None)),
            patch("src.pipeline.run_dialogue", side_effect=fake_no_proposal_dialogue),
        ):
            res_no_prop = run_pipeline(
                {"request_id": "NO_PROP_CLOSE", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "rules_path": rules_path, "client": object(), "results_dir": td},
            )

        self.assertNotEqual(res_no_prop["status"], "SUCCESS")
        self.assertEqual(res_no_prop["status"], "PARTIAL")
        self.assertNotEqual(res_no_prop["validation"]["status"], "PASS")
        self.assertEqual(res_no_prop["validation"]["status"], "REVISE")
        self.assertIsNone(res_no_prop["draft"]["selected"])
        self.assertEqual(res_no_prop["metrics"]["close_reason"], "missing_proposal")
        self.assertTrue(
            any(
                f.get("code") == "MISSING_REQUIRED_FIELD" and f.get("severity") == "CRITICAL"
                for f in res_no_prop["validation"]["findings"]
            )
        )
        self.assertTrue(any("sin una propuesta estructurada" in lim for lim in res_no_prop["limitations"]))

        # Case B: PAIR_LIMIT closure with generic analyst text (no proposal, no schedule)
        pair_limit_session = SessionResult(
            CloseReason.PAIR_LIMIT,
            1,
            3,
            (
                types.SimpleNamespace(role="coordinator", content="Instruction: Revisar documentos.\nInput: corpus."),
                types.SimpleNamespace(role="analyst", content="Solution: Evidencia verificada en el corpus.\nNext request."),
            ),
        )
        pair_limit_dialogue = {
            "task": _fake_task(),
            "session": pair_limit_session,
            "session_id": "S1",
            "llm_calls": 3,
            "attempts": [],
            "diagnostic": None,
            "turn_records": [
                {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed", "session_id": "S1"},
                {"valid": True, "role": "analyst", "sequence": 2, "status": "completed", "session_id": "S1"},
            ],
        }
        with (
            patch("src.pipeline.specify_task", return_value=(_fake_task(), None)),
            patch("src.pipeline.run_dialogue", return_value=pair_limit_dialogue),
        ):
            res_pair_limit = run_pipeline(
                {"request_id": "NO_PROP_PAIR_LIMIT", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "rules_path": rules_path, "client": object(), "results_dir": None, "max_sessions": 1},
            )
        self.assertNotEqual(res_pair_limit["status"], "SUCCESS")
        self.assertEqual(res_pair_limit["status"], "PARTIAL")
        self.assertEqual(res_pair_limit["validation"]["status"], "REVISE")
        self.assertIsNone(res_pair_limit["draft"]["selected"])

        # Case C: Analyst emits partial JSON proposal without schedule (`plan`) or `evaluation_metrics` -> never filled from template
        partial_payload = {
            "status_hint": "PROPOSAL",
            "alternatives": [],
            "selected": {
                "title": "Propuesta incompleta sin cronograma",
                "question": "¿Cómo clasificar riesgo académico con datos abiertos?",
                "objective": "Explorar clasificación preliminar con registros abiertos.",
                "methodology": "Análisis exploratorio y regresión logística en Python.",
                "data_requirements": "Datos públicos abiertos universitarios.",
                "reference_ids": ["D15f9b83c20e9985d"],
                "limitations": ["No se elaboró cronograma ni métricas de evaluación."],
            },
        }
        partial_session = SessionResult(
            CloseReason.LOCAL_CLOSE,
            1,
            3,
            (
                types.SimpleNamespace(role="coordinator", content="Instruction: Formular borrador.\nInput: corpus."),
                _analyst_proposal_turn(partial_payload),
                types.SimpleNamespace(role="coordinator", content="<CAMEL_TASK_DONE>"),
            ),
        )
        partial_dialogue = {
            "task": _fake_task(),
            "session": partial_session,
            "session_id": "S1",
            "llm_calls": 3,
            "attempts": [],
            "diagnostic": None,
            "turn_records": [
                {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed", "session_id": "S1"},
                {"valid": True, "role": "analyst", "sequence": 2, "status": "completed", "session_id": "S1"},
                {"valid": True, "role": "coordinator", "sequence": 3, "status": "completed", "session_id": "S1"},
            ],
        }
        with (
            patch("src.pipeline.specify_task", return_value=(_fake_task(), None)),
            patch("src.pipeline.run_dialogue", return_value=partial_dialogue),
        ):
            res_partial_json = run_pipeline(
                {"request_id": "PARTIAL_JSON_NO_PLAN", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "rules_path": rules_path, "client": object(), "results_dir": None, "max_sessions": 1},
            )
        self.assertNotEqual(res_partial_json["status"], "SUCCESS")
        self.assertEqual(res_partial_json["status"], "PARTIAL")
        self.assertEqual(res_partial_json["validation"]["status"], "REVISE")
        self.assertIsInstance(res_partial_json["draft"]["selected"], dict)
        self.assertEqual(res_partial_json["draft"]["selected"]["plan"], [])
        self.assertEqual(res_partial_json["draft"]["selected"]["evaluation_metrics"], [])
        missing_fields = {
            f.get("field")
            for f in res_partial_json["validation"]["findings"]
            if f.get("code") == "MISSING_REQUIRED_FIELD" and f.get("severity") == "CRITICAL"
        }
        self.assertIn("selected.plan", missing_fields)
        self.assertIn("selected.evaluation_metrics", missing_fields)

    @patch("src.pipeline.specify_task", return_value=(_fake_task(), None))
    @patch("src.pipeline.validate_proposal")
    def test_corrective_session_uses_max_pairs_1_passes_draft_findings_and_tracks_sessions(self, mock_validate, _spec):
        captured_calls = []

        def fake_run_dialogue(request, task, evidence, *, config, client, min_pairs=1, budget=None, previous_draft=None, previous_findings=None, session_id="S1"):
            captured_calls.append(
                {
                    "session_id": session_id,
                    "max_pairs": config.get("max_pairs"),
                    "min_pairs": min_pairs,
                    "previous_draft": previous_draft,
                    "previous_findings": previous_findings,
                    "evidence_has_prev_draft": "previous_draft" in evidence,
                    "evidence_has_prev_findings": "previous_findings" in evidence,
                }
            )
            if session_id == "S1":
                return {
                    "task": task,
                    "session": _fake_session(),
                    "session_id": "S1",
                    "llm_calls": 3,
                    "attempts": [],
                    "diagnostic": None,
                    "turn_records": [
                        {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed", "session_id": "S1"},
                        {"valid": False, "role": "analyst", "sequence": 2, "status": "repeated", "session_id": "S1"},
                    ],
                }
            return {
                "task": task,
                "session": _fake_session(),
                "session_id": "S2",
                "llm_calls": 5,
                "attempts": [],
                "diagnostic": None,
                "turn_records": [
                    {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed", "session_id": "S2"},
                    {"valid": True, "role": "analyst", "sequence": 2, "status": "completed", "session_id": "S2"},
                ],
            }

        initial_finding = {"code": "PLAN_OUT_OF_RANGE", "severity": "CRITICAL", "field": "selected.plan", "message": "Excede plazo"}
        mock_validate.side_effect = [
            {"status": "REVISE", "findings": [initial_finding]},
            {"status": "PASS", "findings": []},
        ]
        with (
            tempfile.TemporaryDirectory() as td,
            patch("src.pipeline.run_dialogue", side_effect=fake_run_dialogue),
        ):
            result = run_pipeline(
                {"request_id": "CORR", "query": "q", "career": None, "skills": [], "months": 4, "data_constraints": []},
                config={
                    "data_engine": self.engine,
                    "rules_path": str(ROOT / "data" / "grounding_rules.json"),
                    "client": object(),
                    "results_dir": td,
                    "max_pairs": 3,
                },
            )
            self.assertEqual(result["status"], "SUCCESS")
            self.assertEqual(result["metrics"]["sessions"], 2)
            self.assertEqual(len(captured_calls), 2)

            # Session 1: initial (max_pairs=3, no previous draft/findings)
            self.assertEqual(captured_calls[0]["session_id"], "S1")
            self.assertEqual(captured_calls[0]["max_pairs"], 3)
            self.assertIsNone(captured_calls[0]["previous_draft"])
            self.assertIsNone(captured_calls[0]["previous_findings"])

            # Session 2: corrective (max_pairs=1, explicit previous_draft & previous_findings)
            self.assertEqual(captured_calls[1]["session_id"], "S2")
            self.assertEqual(captured_calls[1]["max_pairs"], 1)
            self.assertIsNotNone(captured_calls[1]["previous_draft"])
            self.assertIsNotNone(captured_calls[1]["previous_draft"]["selected"])
            self.assertEqual(captured_calls[1]["previous_findings"], [initial_finding])
            self.assertTrue(captured_calls[1]["evidence_has_prev_draft"])
            self.assertTrue(captured_calls[1]["evidence_has_prev_findings"])

            with open(result["trace_path"], encoding="utf-8") as f:
                events = [json.loads(line) for line in f]

            s1_turns = [e for e in events if e["event_type"] == "camel.turn" and e["session_id"] == "S1"]
            s2_turns = [e for e in events if e["event_type"] == "camel.turn" and e["session_id"] == "S2"]
            self.assertEqual(len(s1_turns), 2)
            self.assertEqual(len(s2_turns), 2)
            val_init = next(e for e in events if e["event_type"] == "validation.initial")
            val_fin = next(e for e in events if e["event_type"] == "validation.final")
            self.assertEqual(val_init["session_id"], "S1")
            self.assertEqual(val_fin["session_id"], "S2")

            proto = ev.compute_protocol_metrics(events, system="B")
            corr = ev.compute_correction_metrics(events, system="B")
            self.assertEqual(proto.get("protocol_validity"), 0.75)
            self.assertEqual(corr.get("correction_rate"), 1.0)

    def test_failed_dialogue_never_returns_success(self):
        # Case A: dialogue fails with TURN_FAILED and 0 pairs
        failed_dialogue = {
            "task": _fake_task(),
            "session": SessionResult(CloseReason.TURN_FAILED, 0, 1, ()),
            "session_id": "S1",
            "llm_calls": 2,
            "attempts": [{"duration_s": 0.5, "error_type": "RateLimitError", "http_status": 429}],
            "diagnostic": {"phase": "bilateral", "role": "coordinator", "error_type": "RateLimitError", "http_status": 429},
            "turn_records": [{"valid": False, "role": "coordinator", "sequence": 1, "status": "turn_failed", "session_id": "S1"}],
        }
        with (
            patch("src.pipeline.specify_task", return_value=(_fake_task(), None)),
            patch("src.pipeline.run_dialogue", return_value=failed_dialogue),
        ):
            res = run_pipeline(
                {"request_id": "FAIL_TURN", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "client": object(), "results_dir": None},
            )
        self.assertNotEqual(res["status"], "SUCCESS")
        self.assertEqual(res["status"], "PARTIAL")
        self.assertIsNone(res["draft"]["selected"])

        # Case B: dialogue raises an unexpected exception
        with (
            patch("src.pipeline.specify_task", return_value=(_fake_task(), None)),
            patch("src.pipeline.run_dialogue", side_effect=RuntimeError("provider down")),
        ):
            res_exc = run_pipeline(
                {"request_id": "FAIL_EXC", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "client": object(), "results_dir": None},
            )
        self.assertNotEqual(res_exc["status"], "SUCCESS")
        self.assertEqual(res_exc["status"], "PARTIAL")
        self.assertIsNone(res_exc["draft"]["selected"])

        # Case C: dialogue fails with INVALID_FORMAT and no evidence -> FAILED
        empty_task = {**_fake_task(), "retrieval_query": "zxqvjunknownword"}
        invalid_dialogue = {
            "task": empty_task,
            "session": SessionResult(CloseReason.INVALID_FORMAT, 0, 2, ()),
            "session_id": "S1",
            "llm_calls": 3,
            "attempts": [],
            "diagnostic": None,
            "turn_records": [{"valid": False, "role": "coordinator", "sequence": 1, "status": "invalid", "session_id": "S1"}],
        }
        with (
            patch("src.pipeline.specify_task", return_value=(empty_task, None)),
            patch("src.pipeline.run_dialogue", return_value=invalid_dialogue),
        ):
            res_empty = run_pipeline(
                {"request_id": "FAIL_EMPTY", "query": "zxqvjunknownword", "months": 4},
                config={"data_engine": self.engine, "client": object(), "results_dir": None},
            )
        self.assertEqual(res_empty["status"], "FAILED")
        self.assertIsNone(res_empty["draft"]["selected"])

        # Case D: corrective session fails -> final status must NOT be SUCCESS
        corr_fail = {
            "task": _fake_task(),
            "session": SessionResult(CloseReason.TIME_LIMIT, 0, 1, ()),
            "session_id": "S2",
            "llm_calls": 4,
            "attempts": [],
            "diagnostic": {"error_type": "TimeoutError"},
            "turn_records": [],
        }
        with (
            patch("src.pipeline.specify_task", return_value=(_fake_task(), None)),
            patch("src.pipeline.run_dialogue", side_effect=[_fake_dialogue_result("S1"), corr_fail]),
            patch(
                "src.pipeline.validate_proposal",
                side_effect=[
                    {"status": "REVISE", "findings": [{"code": "X", "severity": "CRITICAL", "field": "selected.plan"}]},
                    {"status": "PASS", "findings": []},
                ],
            ),
        ):
            res_corr_fail = run_pipeline(
                {"request_id": "CORR_FAIL", "query": "aprendizaje", "months": 4},
                config={"data_engine": self.engine, "client": object(), "results_dir": None},
            )
        self.assertNotEqual(res_corr_fail["status"], "SUCCESS")
        self.assertEqual(res_corr_fail["status"], "PARTIAL")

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
        self.assertIsNone(result["draft"]["selected"])

    def test_trace_observer_receives_authentic_pipeline_events(self):
        events = []
        result = run_pipeline(
            {"request_id": "OBSERVE", "query": "aprendizaje"},
            config={"client": None, "results_dir": None, "trace_observer": events.append},
        )
        stages = {event["stage"] for event in events}
        self.assertTrue({"task_specification", "evidence_retrieval", "report_generation", "final_control", "pipeline"} <= stages)
        self.assertEqual(events[-1]["event_type"], "run.end")
        self.assertEqual(events[-1]["status"], result["status"])

    def test_no_client_partial(self):
        result = run_pipeline(
            {"request_id": "R2", "query": "zxqvjunknownword", "career": None, "skills": [], "months": None, "data_constraints": []},
            config={"data_engine": self.engine, "results_dir": None},
        )
        self.assertEqual(result["status"], "PARTIAL")
        self.assertIsNone(result["task"])
        self.assertIn("documents", result["evidence"])

    def _run_semantic_audit_flow(self, final_reply, *, max_calls=18):
        import httpx
        from openai import OpenAI
        from src.m01 import BASE_URL

        request = {"request_id": "ROLES_HTTP", "query": "aprendizaje", "months": 4}
        refs = [doc["document_id"] for doc in self.engine.retrieve(request["query"], k=5)]
        initial = _sample_proposal_payload(refs)
        revised = _sample_proposal_payload(refs)
        revised["selected"]["objective"] = "Compare interpretable models on public academic records."
        finding = {
            "code": "CLAIM_UNSUPPORTED", "severity": "CRITICAL", "field": "selected.objective",
            "message": "The objective overstates what the evidence supports.",
            "action": "Limit the objective to a comparison on public academic records.",
        }
        instructions = "Instruction: Formulate a grounded proposal.\nInput: EvidencePack."
        replies = iter((
            json.dumps({k: _fake_task()[k] for k in ("research_interest", "scope", "unknowns", "clarification_questions")}),
            instructions, _analyst_proposal_turn(initial).content, "<CAMEL_TASK_DONE>",
            json.dumps({"findings": [finding]}),
            instructions, _analyst_proposal_turn(revised).content, "<CAMEL_TASK_DONE>",
            final_reply,
        ))
        messages = []
        now = [0.0]

        def respond(req):
            messages.append(json.loads(req.content))
            content = next(replies)
            if isinstance(content, Exception):
                raise content
            return httpx.Response(200, json={
                "id": "offline", "object": "chat.completion", "created": 0, "model": "gemini-3.1-flash-lite",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            })

        with tempfile.TemporaryDirectory() as td, OpenAI(
            api_key="offline", base_url=BASE_URL, max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(respond)),
        ) as client:
            result = run_pipeline(request, config={
                "data_engine": self.engine, "client": client, "results_dir": td,
                "max_calls": max_calls,
                "rate_limiter": ev.SharedRateLimiter(
                    clock=lambda: now[0], sleep_fn=lambda delay: now.__setitem__(0, now[0] + delay),
                ),
            })
            events = [json.loads(line) for line in Path(result["trace_path"]).read_text(encoding="utf-8").splitlines()]
        return result, messages, events, initial, revised

    def test_real_roles_consume_semantic_findings_and_correct_the_proposal(self):
        result, requests, events, initial, revised = self._run_semantic_audit_flow('{"findings":[]}')
        messages = [request["messages"] for request in requests]
        self.assertEqual(result["status"], "SUCCESS", result["limitations"])
        self.assertEqual(len(messages), 9)
        self.assertEqual(result["metrics"]["llm_calls"], 9)
        self.assertTrue(all(r["model"] == "gemini-3.1-flash-lite" for r in requests))
        self.assertEqual([i for i, r in enumerate(requests) if "response_format" in r], [0, 4, 8])
        spec_format = requests[0]["response_format"]
        self.assertEqual(spec_format["json_schema"]["name"], "task_spec")
        self.assertNotIn("strict", spec_format["json_schema"])
        self.assertEqual(
            spec_format["json_schema"]["schema"]["required"],
            ["research_interest", "scope", "unknowns", "clarification_questions"],
        )
        for i in (4, 8):
            response_format = requests[i]["response_format"]
            self.assertEqual(response_format["type"], "json_schema")
            self.assertNotIn("strict", response_format["json_schema"])
            self.assertEqual(response_format["json_schema"]["name"], "semantic_audit")
            schema = response_format["json_schema"]["schema"]
            self.assertEqual(schema["required"], ["findings"])
            findings = schema["properties"]["findings"]
            self.assertEqual(findings["type"], "array")
            item = findings["items"]
            self.assertCountEqual(item["required"], ["code", "field", "severity", "message", "action"])
            self.assertEqual(item["properties"]["severity"]["enum"], ["CRITICAL", "WARNING", "INFO"])
        self.assertIn("GR001", messages[1][-1]["content"])
        self.assertIn('"previous_findings"', messages[5][-1]["content"])
        self.assertIn("CLAIM_UNSUPPORTED", messages[5][-1]["content"])
        self.assertIn(initial["selected"]["objective"], messages[4][-1]["content"])
        self.assertIn(revised["selected"]["objective"], messages[8][-1]["content"])

        # R15: the real EvidencePack travels through the AutoGen/CAMEL transport.
        coordinator_payload = json.loads(messages[1][-1]["content"])
        analyst_payload = json.loads(messages[2][-1]["content"])
        audit_payload = json.loads(messages[4][-1]["content"])
        evidence_ids = [doc["document_id"] for doc in result["evidence"]["documents"]]
        self.assertTrue(evidence_ids)
        for payload in (coordinator_payload, analyst_payload, audit_payload):
            self.assertEqual([doc["document_id"] for doc in payload["evidence"]["documents"]], evidence_ids)
        self.assertEqual(coordinator_payload["task"]["constraints"]["months"], 4)
        self.assertEqual(analyst_payload["task"]["constraints"]["months"], 4)
        self.assertEqual(result["grounding"]["backend"], "autogen")
        self.assertEqual(result["roles"]["grounding"]["backend"], "autogen")
        self.assertTrue(result["evidence"]["research_lines"])
        self.assertIn("GR001", {hint["rule_id"] for hint in result["evidence"]["grounding_hints"]})
        self.assertEqual({event["run_id"] for event in events}, {"ROLES_HTTP"})
        evidence_event = [e for e in events if e["event_type"] == "evidence"][0]
        self.assertEqual(evidence_event["corpus_version"], self.engine.corpus_version)
        self.assertIn(revised["selected"]["objective"], result["report"])
        self.assertEqual([e["status"] for e in events if e["event_type"] in {
            "validation.initial", "validation.final",
        }], ["REVISE", "PASS"])
        for role in M02_FUNCTIONAL_ROLES:
            self.assertTrue(result["roles"][role]["active"], role)

    def test_final_semantic_audit_accepts_one_json_fence_without_extra_calls(self):
        result, messages, events, _, _ = self._run_semantic_audit_flow('```json\n{"findings":[]}\n```')
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["validation"]["status"], "PASS")
        self.assertEqual(len(messages), 9)
        self.assertEqual([e["status"] for e in events if e["event_type"] == "validation.semantic"],
                         ["completed", "completed"])

    def test_final_semantic_audit_failures_remain_blocking_and_sanitized(self):
        cases = (
            ("  ", "empty_response", 9),
            ("{private-response-marker", "invalid_json", 9),
            ('{"findings":[],"findings":[{"message":"private-response-marker"}]}', "invalid_json", 9),
            ('{"findings":[{"message":"private-response-marker"}]}', "invalid_schema", 9),
            (RuntimeError("private-response-marker"), "local_exception", 9),
            ('{"findings":[]}', "budget_exhausted", 8),
        )
        for response, reason, calls in cases:
            with self.subTest(reason=reason):
                result, messages, events, _, _ = self._run_semantic_audit_flow(response, max_calls=calls)
                self.assertEqual(result["status"], "PARTIAL")
                self.assertEqual(result["validation"]["status"], "REVISE")
                codes = [f["code"] for f in result["validation"]["findings"]]
                self.assertIn("SEMANTIC_AUDIT_UNAVAILABLE", codes)
                self.assertIn("SEMANTIC_REVIEW_PENDING", codes)
                self.assertIn("CLAIM_UNSUPPORTED", codes)
                self.assertTrue(any(
                    f.get("code") == "CLAIM_UNSUPPORTED" and f.get("pending") is True
                    for f in result["validation"]["findings"]
                ))
                self.assertTrue(all(code in {
                    "SEMANTIC_AUDIT_UNAVAILABLE", "EVIDENCE_CONTENT_MISSING",
                    "CLAIM_UNSUPPORTED", "SEMANTIC_REVIEW_PENDING",
                } for code in codes))
                self.assertEqual(len(messages), calls)
                self.assertEqual(result["metrics"]["llm_calls"], calls)
                self.assertEqual(result["metrics"]["sessions"], 2)
                audit = [e for e in events if e["event_type"] == "validation.semantic"][-1]
                self.assertEqual(audit["session_id"], "S2")
                self.assertEqual(audit["status"], "FAILED")
                self.assertEqual(audit["diagnostic"]["reason"], reason)
                self.assertNotIn("private-response-marker", json.dumps(events) + result["report"])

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
                    _analyst_proposal_turn(_sample_proposal_payload(["D622b1aae890b9e98", "D15f9b83c20e9985d"])),
                    types.SimpleNamespace(role="coordinator", content="<CAMEL_TASK_DONE>"),
                ),
            ),
            "session_id": "S1",
            "llm_calls": 4,
            "attempts": [{"duration_s": 0.1, "error_type": None, "http_status": 200}],
            "diagnostic": None,
            "turn_records": [
                {"valid": True, "role": "coordinator", "sequence": 1, "status": "completed", "session_id": "S1"},
                {"valid": True, "role": "analyst", "sequence": 2, "status": "completed", "session_id": "S1"},
                {"valid": True, "role": "coordinator", "sequence": 3, "status": "completed", "session_id": "S1"},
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
            self.assertEqual(res["metrics"]["sessions"], 1)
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


class G2RegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = ROOT / "tests" / "fixtures" / "g2_run_v17" / "run.json"
        if not fixture.is_file():
            raise unittest.SkipTest("G2 real-run fixture is not shipped in the packaged tests")
        cls.data = json.loads(fixture.read_text(encoding="utf-8"))

    def test_corrective_brief_transfers_every_action(self):
        brief = _corrective_brief(self.data["validation_initial"]["findings"])
        self.assertIn("[CRITICAL] DATA_AVAILABILITY_RISK", brief)
        self.assertIn("contingency plan", brief)
        self.assertIn("Acción:", brief)

    def test_report_renders_plan_table_and_references(self):
        report = _generate_report(self.data)
        self.assertIn("### Cronograma", report)
        self.assertIn("| Actividad | Inicio (sem) | Fin (sem) |", report)
        self.assertIn("Referencias del corpus", report)
        self.assertNotIn("Cronograma: [{", report)
        self.assertIn("ningún documento recuperado tiene resumen", report)


if __name__ == "__main__":
    unittest.main()
