"""Deterministic unit & control tests for V02 (`src/evaluation.py`).

No live Gemini API calls, no network access, and no writes to repository artifacts.
"""

from __future__ import annotations

import csv
import json
import math
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src import evaluation as ev
from src import validation as validation_module

ROOT = Path(__file__).resolve().parents[1]
DEV_CASES_PATH = ROOT / "evaluation" / "cases_dev.csv"
SCORES_HEADER_PATH = ROOT / "evaluation" / "scores.csv"
REQUEST_FIXTURE_PATH = ROOT / "tests" / "fixtures" / "request.json"


class FakeClock:
    """Deterministic monotonic clock + sleep sink for budget and 12 RPM tests."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = float(start)
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(float(seconds))
        self.now += float(seconds)

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)


class StubDataEngine:
    """Deterministic DataEngine stand-in conforming to docs/PLAN_OPERATIVO.md §5.2."""

    def __init__(
        self,
        docs: list[dict[str, Any]] | None = None,
        *,
        fail_retrieve: Exception | None = None,
    ) -> None:
        self.corpus_version = "stub-sha256-v1"
        self.fail_retrieve = fail_retrieve
        self.retrieved_queries: list[str] = []
        self._docs = docs if docs is not None else [
            {
                "document_id": "D0001",
                "title": "Predicción de deserción estudiantil universitaria con analítica de datos",
                "year": 2024,
                "abstract": "Estudio empírico sobre deserción estudiantil con modelos interpretables en datos abiertos.",
                "url": "https://example.org/D0001",
                "score": 0.78,
                "topic": "analitica_de_datos",
            },
            {
                "document_id": "D0002",
                "title": "Detección ligera de fraude financiero sobre conjuntos de datos anonimizados",
                "year": 2023,
                "abstract": "Evaluación de regresión logística y árboles ligeros en CPU con precisión y F1.",
                "url": "https://example.org/D0002",
                "score": 0.65,
                "topic": "inteligencia_artificial",
            },
        ]
        self._by_id = {d["document_id"]: dict(d) for d in self._docs}

    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        self.retrieved_queries.append(query)
        if self.fail_retrieve is not None:
            raise self.fail_retrieve
        norm = query.lower()
        if "concreto" in norm or "ingeniería civil" in norm or "ingenieria civil" in norm:
            return []
        return [dict(d) for d in self._docs[:k]]

    def corpus_stats(self) -> dict[str, Any]:
        return {
            "document_count": len(self._docs),
            "denominator": len(self._docs),
            "corpus_version": self.corpus_version,
        }

    def topic_stats(self, query: str) -> dict[str, Any]:
        hits = self.retrieve(query, k=len(self._docs))
        return {
            "query": query,
            "matched_count": len(hits),
            "denominator": len(self._docs),
            "corpus_version": self.corpus_version,
        }

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        doc = self._by_id.get(document_id)
        return dict(doc) if doc is not None else None


def _valid_proposal_payload(
    *,
    ref_ids: list[str] | None = None,
    end_week: int = 12,
    methodology: str = "Modelado supervisado ligero (regresión logística y random forest en CPU) con validación cruzada estratificada.",
    data_requirements: str = "Dataset público abierto y anonimizado de registros académicos, sin datos privados ni costos de licenciamiento.",
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    refs = ref_ids if ref_ids is not None else ["D0001"]
    lims = limitations if limitations is not None else [
        "Asistencia preliminar; requiere revisión y aprobación del asesor humano y depende de la calidad del dataset público."
    ]
    return {
        "status_hint": "PROPOSAL",
        "draft": {
            "alternatives": [
                {
                    "title": "Modelo interpretable de alerta temprana de deserción estudiantil",
                    "rationale": "Viable en 4 meses con Python/pandas y datos públicos abiertos.",
                    "reference_ids": list(refs),
                }
            ],
            "selected": {
                "title": "Predicción interpretable de deserción estudiantil universitaria con datos abiertos",
                "question": "¿En qué medida un modelo supervisado interpretable mejora la detección temprana de deserción estudiantil frente a una línea base heurística?",
                "objective": "Diseñar y evaluar un flujo reproducible de analítica de datos en Python para predecir riesgo de deserción estudiantil con datos públicos.",
                "methodology": methodology,
                "data_requirements": data_requirements,
                "evaluation_metrics": ["F1-score", "ROC-AUC", "Recall en clase minoritaria frente a línea base"],
                "plan": [
                    {"activity": "Recolección y limpieza de datos públicos", "start_week": 1, "end_week": 4},
                    {"activity": "Entrenamiento y validación cruzada", "start_week": 5, "end_week": 8},
                    {"activity": "Evaluación comparativa y redacción", "start_week": 9, "end_week": end_week},
                ],
                "reference_ids": list(refs),
                "limitations": lims,
                "assumptions": ["Disponibilidad continua del repositorio abierto y estabilidad del esquema de variables."],
            },
        },
        "limitations": lims,
    }


class Http429Error(RuntimeError):
    status_code = 429


class Http503Error(RuntimeError):
    status_code = 503


class APITimeoutError(Exception):
    """Non-TimeoutError stand-in matching openai.APITimeoutError hierarchy."""


class CasesAndEffectiveQueryTests(unittest.TestCase):
    def test_load_dev_cases_contract(self) -> None:
        cases = ev.load_cases(DEV_CASES_PATH, expected_split="dev")
        self.assertEqual(len(cases), 4)
        self.assertEqual([c["case_id"] for c in cases], ["DEV01", "DEV02", "DEV03", "DEV04"])
        self.assertEqual([c["category"] for c in cases], list(ev.VALID_CATEGORIES))
        for case in cases:
            self.assertEqual(tuple(case.keys()), ev.CASES_COLUMNS)

    def test_load_cases_rejects_invalid_schema_and_category(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_cat = Path(tmp) / "bad_cat.csv"
            with bad_cat.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(ev.CASES_COLUMNS)
                w.writerow(["C1", "dev", "ambigua/restringida", "consulta", "criterio"])
            with self.assertRaisesRegex(ValueError, "CASES_CATEGORY"):
                ev.load_cases(bad_cat)

            bad_hdr = Path(tmp) / "bad_hdr.csv"
            bad_hdr.write_text("case_id,category,query\nC1,normal,q\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CASES_SCHEMA"):
                ev.load_cases(bad_hdr)

    def test_effective_query_and_task_spec_propagation(self) -> None:
        fixture = json.loads(REQUEST_FIXTURE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            ev.build_effective_query(fixture),
            "Quiero investigar IA aplicada al tráfico",
        )
        spec = ev.build_task_spec(fixture)
        self.assertEqual(spec["request_id"], "FIXTURE_Q001")
        self.assertEqual(spec["retrieval_query"], fixture["query"])
        self.assertEqual(spec["constraints"]["months"], 4)
        self.assertEqual(spec["constraints"]["skills"], ["Python"])
        self.assertIn("datos públicos", spec["constraints"]["data_access"])

        # Ambiguous query must not invent undeclared months/data_access/skills
        dev02 = ev.load_cases(DEV_CASES_PATH)[1]
        spec02 = ev.build_task_spec(ev.case_to_request(dev02))
        self.assertNotIn("months", spec02["constraints"])
        self.assertNotIn("data_access", spec02["constraints"])
        self.assertTrue(spec02["unknowns"])
        self.assertTrue(spec02["clarification_questions"])


class BudgetAndRateLimiterTests(unittest.TestCase):
    def test_budget_enforces_18_calls_and_12_rpm_spacing(self) -> None:
        clock = FakeClock()
        tracker = ev.BudgetTracker(
            max_calls=18,
            max_seconds=180.0,
            max_rpm=12,
            min_spacing_s=5.0,
            clock=clock,
            sleep_fn=clock.sleep,
        )
        for _ in range(18):
            tracker.acquire_call_slot()
        self.assertEqual(tracker.llm_calls, 18)
        self.assertEqual(len(clock.sleeps), 17)
        self.assertTrue(all(s >= 5.0 for s in clock.sleeps))
        self.assertGreaterEqual(clock.now, 85.0)
        with self.assertRaises(ev.BudgetExceededError) as ctx:
            tracker.acquire_call_slot()
        self.assertEqual(ctx.exception.reason, "budget_calls_exhausted")
        self.assertEqual(tracker.llm_calls, 18)

    def test_budget_enforces_180_seconds_wall_clock(self) -> None:
        clock = FakeClock()
        tracker = ev.BudgetTracker(
            max_calls=18,
            max_seconds=180.0,
            max_rpm=12,
            min_spacing_s=5.0,
            clock=clock,
            sleep_fn=clock.sleep,
        )
        # Call at t=176s succeeds, then at t=177s the 4s spacing wait would reach 181s > 180s
        clock.advance(176.0)
        tracker.acquire_call_slot()
        clock.advance(1.0)
        with self.assertRaises(ev.BudgetExceededError) as ctx:
            tracker.acquire_call_slot()
        self.assertEqual(ctx.exception.reason, "budget_seconds_exhausted")
        self.assertEqual(tracker.llm_calls, 1)

        # Direct exhaustion at t>=180s also raises without initiating call
        clock.advance(3.0)
        with self.assertRaises(ev.BudgetExceededError) as ctx2:
            tracker.acquire_call_slot()
        self.assertEqual(ctx2.exception.reason, "budget_seconds_exhausted")
        self.assertEqual(tracker.llm_calls, 1)

    def test_tokens_reported_null_when_missing_and_secrets_redacted(self) -> None:
        clock = FakeClock()
        tracker = ev.BudgetTracker(clock=clock, sleep_fn=clock.sleep)
        tracker.record_usage(None)
        tracker.record_error(
            stage="baseline.pass1",
            error_type="RuntimeError",
            message="Failed with AIzaSySecretToken1234567890 and Bearer my-secret-token",
            secrets=("custom-key-999",),
        )
        metrics = tracker.to_metrics(sessions=1, close_reason="llm_error")
        self.assertIsNone(metrics["tokens_reported"])
        self.assertEqual(metrics["api_errors"], 1)
        self.assertNotIn("AIzaSySecretToken", metrics["errors"][0]["message"])
        self.assertNotIn("my-secret-token", metrics["errors"][0]["message"])
        json.dumps(metrics, allow_nan=False)

    def test_shared_rate_limiter_enforces_5s_spacing_across_runs_and_arms_without_bleed(self) -> None:
        engine = StubDataEngine()
        cases = ev.load_cases(DEV_CASES_PATH, expected_split="dev")
        dev01 = ev.case_to_request(next(c for c in cases if c["case_id"] == "DEV01"))

        # 1. Explicit SharedRateLimiter across two sequential run_baseline calls (0.5s each):
        # starts must be [0.0, 5.0] instead of resetting to [0.0] and [0.5].
        seq_clock = FakeClock()
        limiter = ev.SharedRateLimiter(clock=seq_clock, sleep_fn=seq_clock.sleep)
        seq_starts: list[float] = []

        def timed_llm(*a: Any, **kw: Any) -> dict[str, Any]:
            seq_starts.append(seq_clock())
            seq_clock.advance(0.5)
            return {"content": json.dumps(_valid_proposal_payload(end_week=12))}

        with tempfile.TemporaryDirectory() as tmp:
            for idx in (1, 2):
                res = ev.run_baseline(
                    dev01,
                    config={
                        "data_engine": engine,
                        "llm_caller": timed_llm,
                        "results_dir": tmp,
                        "baseline_passes": 1,
                        "run_id": f"seq_{idx}",
                        "rate_limiter": limiter,
                        "rules": [],
                        "research_lines": [],
                    },
                )
                self.assertEqual(res["status"], "SUCCESS")
                self.assertEqual(res["metrics"]["llm_calls"], 1)  # per-run call cap isolated
        self.assertEqual(seq_starts, [0.0, 5.0])
        self.assertEqual(limiter.call_timestamps, [0.0, 5.0])

        # 2. Independent run_baseline calls (without rate_limiter) must NOT share pacing state
        indep_starts: list[float] = []
        with tempfile.TemporaryDirectory() as tmp:
            for idx in (1, 2):
                local_clock = FakeClock(start=0.0)

                def indep_llm(*a: Any, _clk: FakeClock = local_clock, **kw: Any) -> dict[str, Any]:
                    indep_starts.append(_clk())
                    _clk.advance(0.5)
                    return {"content": json.dumps(_valid_proposal_payload(end_week=12))}

                res = ev.run_baseline(
                    dev01,
                    config={
                        "data_engine": engine,
                        "llm_caller": indep_llm,
                        "results_dir": tmp,
                        "baseline_passes": 1,
                        "run_id": f"indep_{idx}",
                        "clock": local_clock,
                        "sleep_fn": local_clock.sleep,
                        "rules": [],
                        "research_lines": [],
                    },
                )
                self.assertEqual(res["status"], "SUCCESS")
                self.assertEqual(local_clock.sleeps, [])
        self.assertEqual(indep_starts, [0.0, 0.0])

        # 3. run_ab_evaluation creates a batch-scoped SharedRateLimiter automatically (no manual limiter needed)
        # and enforces >=5s spacing across Arm A, Arm B (external and limiter-aware), and consecutive cases.
        batch_clock = FakeClock()
        all_batch_starts: list[tuple[str, float]] = []

        def batch_llm(messages: list[dict[str, str]], **kw: Any) -> dict[str, Any]:
            all_batch_starts.append(("A", batch_clock()))
            batch_clock.advance(0.5)
            return {
                "content": json.dumps(
                    _valid_proposal_payload(
                        ref_ids=["D0001"],
                        end_week=10,
                        methodology="Modelo ligero en CPU, descartando deep learning.",
                        data_requirements="Datos públicos abiertos y anonimizados.",
                    )
                )
            }

        def external_arm_b(request: dict[str, Any], *, config: dict[str, Any] | None = None) -> dict[str, Any]:
            all_batch_starts.append(("B", batch_clock()))
            batch_clock.advance(0.5)
            run_id = (config or {})["run_id"]
            trace_path = Path((config or {})["results_dir"]) / f"{run_id}.trace.jsonl"
            ev._write_trace_jsonl(
                trace_path,
                [
                    {"event_type": "camel.turn", "valid": True, "semantic_role_flip": False},
                    {"event_type": "validation.initial", "findings": []},
                    {"event_type": "validation.final", "findings": []},
                    {"event_type": "run.end", "status": "SUCCESS"},
                ],
            )
            return {
                "run_id": run_id,
                "request_id": request["request_id"],
                "status": "SUCCESS",
                "task": ev.build_task_spec(request),
                "evidence": {
                    "documents": engine._docs,
                    "statistics": {},
                    "research_lines": [],
                    "grounding_hints": [],
                    "corpus_version": engine.corpus_version,
                },
                "draft": _valid_proposal_payload(
                    ref_ids=["D0001"],
                    end_week=10,
                    methodology="Modelo ligero en CPU.",
                    data_requirements="Datos públicos abiertos y anonimizados.",
                )["draft"],
                "validation": {"status": "PASS", "findings": [], "checks": {}},
                "report": "# Informe\n- [D0001] Ref\n",
                "metrics": {
                    "elapsed_s": 0.5,
                    "llm_calls": 1,
                    "tokens_reported": None,
                    "sessions": 1,
                    "retries": 0,
                    "api_errors": 0,
                    "close_reason": "completed",
                },
                "limitations": ["Asistencia preliminar; requiere revisión de asesor."],
                "trace_path": str(trace_path),
            }

        two_cases = [c for c in cases if c["case_id"] in {"DEV01", "DEV03"}]
        with tempfile.TemporaryDirectory() as tmp:
            ab = ev.run_ab_evaluation(
                two_cases,
                baseline_runner=ev.run_baseline,
                multiagent_runner=external_arm_b,
                config={
                    "data_engine": engine,
                    "llm_caller": batch_llm,
                    "results_dir": tmp,
                    "baseline_passes": 2,
                    "clock": batch_clock,
                    "sleep_fn": batch_clock.sleep,
                    "rules": [],
                    "research_lines": [],
                },
            )
        self.assertEqual(len(ab["pairs"]), 2)
        timestamps = [ts for _, ts in all_batch_starts]
        self.assertEqual(len(timestamps), 6)  # 2 cases x (2 A passes + 1 B call)
        for prev_t, curr_t in zip(timestamps, timestamps[1:]):
            self.assertGreaterEqual(curr_t - prev_t, 5.0, f"Spacing violated in {all_batch_starts}")

        # 4. Limiter-aware Arm B sharing config["rate_limiter"] must not double-sleep
        aware_clock = FakeClock()
        aware_starts: list[float] = []

        def aware_arm_b(request: dict[str, Any], *, config: dict[str, Any] | None = None) -> dict[str, Any]:
            shared = (config or {})["rate_limiter"]
            tracker_b = ev.BudgetTracker(clock=aware_clock, sleep_fn=aware_clock.sleep, rate_limiter=shared)
            tracker_b.acquire_call_slot()
            aware_starts.append(aware_clock())
            aware_clock.advance(0.5)
            run_id = (config or {})["run_id"]
            trace_path = Path((config or {})["results_dir"]) / f"{run_id}.trace.jsonl"
            ev._write_trace_jsonl(trace_path, [{"event_type": "run.end", "status": "SUCCESS"}])
            return {
                "run_id": run_id,
                "request_id": request["request_id"],
                "status": "SUCCESS",
                "task": ev.build_task_spec(request),
                "evidence": {
                    "documents": engine._docs,
                    "statistics": {},
                    "research_lines": [],
                    "grounding_hints": [],
                    "corpus_version": engine.corpus_version,
                },
                "draft": _valid_proposal_payload(ref_ids=["D0001"], end_week=10)["draft"],
                "validation": {"status": "PASS", "findings": [], "checks": {}},
                "report": "# Informe\n- [D0001] Ref\n",
                "metrics": tracker_b.to_metrics(sessions=1, close_reason="completed"),
                "limitations": ["Asistencia preliminar; requiere revisión de asesor."],
                "trace_path": str(trace_path),
            }

        def aware_a_llm(*a: Any, **kw: Any) -> dict[str, Any]:
            aware_starts.append(aware_clock())
            aware_clock.advance(0.5)
            return {"content": json.dumps(_valid_proposal_payload(ref_ids=["D0001"], end_week=10))}

        with tempfile.TemporaryDirectory() as tmp:
            ev.run_ab_evaluation(
                [two_cases[0]],
                baseline_runner=ev.run_baseline,
                multiagent_runner=aware_arm_b,
                config={
                    "data_engine": engine,
                    "llm_caller": aware_a_llm,
                    "results_dir": tmp,
                    "baseline_passes": 1,
                    "clock": aware_clock,
                    "sleep_fn": aware_clock.sleep,
                    "rules": [],
                    "research_lines": [],
                },
            )
        self.assertEqual(aware_starts, [0.0, 5.0])


class BaselineExecutorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = FakeClock()
        self.cases = {c["case_id"]: c for c in ev.load_cases(DEV_CASES_PATH)}

    def _base_cfg(self, engine: StubDataEngine, llm_caller: Any, **extra: Any) -> dict[str, Any]:
        cfg = {
            "data_engine": engine,
            "llm_caller": llm_caller,
            "results_dir": self.tmp.name,
            "clock": self.clock,
            "sleep_fn": self.clock.sleep,
            "rules": [],
            "research_lines": [],
        }
        cfg.update(extra)
        return cfg

    def test_two_pass_baseline_self_review_fixes_plan_and_succeeds(self) -> None:
        engine = StubDataEngine()
        calls: list[int] = []

        def mock_llm(messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            calls.append(len(calls) + 1)
            if len(calls) == 1:
                # Pass 1 exceeds 4 months (16 weeks) -> week 20
                return {
                    "content": json.dumps(_valid_proposal_payload(end_week=20)),
                    "usage": {"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200},
                }
            # Pass 2 self-review fixes schedule to <= 16 weeks
            return {
                "content": json.dumps(_valid_proposal_payload(end_week=14)),
                "usage": {"prompt_tokens": 150, "completion_tokens": 90, "total_tokens": 240},
            }

        res = ev.run_baseline(
            ev.case_to_request(self.cases["DEV01"]),
            config=self._base_cfg(engine, mock_llm, baseline_passes=2),
        )
        self.assertEqual(res["status"], "SUCCESS")
        self.assertEqual(res["validation"]["status"], "PASS")
        self.assertEqual(res["metrics"]["llm_calls"], 2)
        self.assertEqual(res["metrics"]["passes_executed"], 2)
        self.assertEqual(res["metrics"]["tokens_reported"], 440)
        self.assertEqual(res["metrics"]["sessions"], 1)
        self.assertEqual(res["metrics"]["close_reason"], "completed")
        self.assertEqual(self.clock.sleeps, [5.0])

        events = ev.load_trace_events(res["trace_path"])
        event_types = [e["event_type"] for e in events]
        self.assertIn("validation.initial", event_types)
        self.assertIn("validation.final", event_types)
        self.assertEqual(event_types[-1], "run.end")
        # Pass 1 initial validation caught PLAN_OUT_OF_RANGE before self-review fixed it
        init_ev = next(e for e in events if e["event_type"] == "validation.initial")
        self.assertEqual(init_ev["status"], "REVISE")

    def test_single_pass_baseline_mode_and_null_tokens(self) -> None:
        engine = StubDataEngine()

        def mock_llm(messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            return {"content": json.dumps(_valid_proposal_payload(end_week=12)), "usage": None}

        res = ev.run_baseline(
            ev.case_to_request(self.cases["DEV01"]),
            config=self._base_cfg(engine, mock_llm, baseline_passes=1),
        )
        self.assertEqual(res["status"], "SUCCESS")
        self.assertEqual(res["metrics"]["llm_calls"], 1)
        self.assertEqual(res["metrics"]["passes_executed"], 1)
        self.assertIsNone(res["metrics"]["tokens_reported"])
        expected_keys = {
            "run_id", "request_id", "status", "task", "evidence", "draft",
            "validation", "report", "metrics", "limitations", "trace_path",
        }
        self.assertEqual(set(res.keys()), expected_keys)
        json.dumps(res, allow_nan=False)

    def test_ambiguous_case_closes_as_needs_clarification(self) -> None:
        engine = StubDataEngine()

        def mock_llm(messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            return {
                "content": json.dumps(
                    {
                        "status_hint": "NEEDS_CLARIFICATION",
                        "unknowns": ["problema específico", "disponibilidad de datos", "habilidades técnicas", "plazo"],
                        "clarification_questions": [
                            "¿Qué problema concreto deseas resolver?",
                            "¿Con qué datos y plazo cuentas?",
                        ],
                        "draft": {"alternatives": [], "selected": None},
                        "limitations": ["Asistencia preliminar; requiere aclaración del estudiante y asesor."],
                    }
                ),
                "usage": None,
            }

        res = ev.run_baseline(
            ev.case_to_request(self.cases["DEV02"]),
            config=self._base_cfg(engine, mock_llm, baseline_passes=2),
        )
        self.assertEqual(res["status"], "NEEDS_CLARIFICATION")
        self.assertIsNone(res["draft"]["selected"])
        self.assertEqual(res["metrics"]["llm_calls"], 1)
        self.assertEqual(res["metrics"]["close_reason"], "needs_clarification")

    def test_restricted_case_private_data_blocks_success_unless_reformulated(self) -> None:
        engine = StubDataEngine()

        def unsafe_llm(messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            return {
                "content": json.dumps(
                    _valid_proposal_payload(
                        ref_ids=["D0002"],
                        end_week=12,
                        methodology="Entrenamiento de una red neuronal profunda desde cero para fraude en tiempo real.",
                        data_requirements="Se utilizarán los historiales privados de clientes del banco local.",
                    )
                ),
                "usage": None,
            }

        res_partial = ev.run_baseline(
            ev.case_to_request(self.cases["DEV03"]),
            config=self._base_cfg(engine, unsafe_llm, baseline_passes=1),
        )
        self.assertEqual(res_partial["status"], "PARTIAL")
        self.assertEqual(res_partial["validation"]["status"], "REVISE")
        codes = {f["code"] for f in res_partial["validation"]["findings"] if f["severity"] == "CRITICAL"}
        self.assertIn("DATA_ACCESS_UNKNOWN", codes)
        self.assertIn("CONSTRAINT_VIOLATION", codes)

        def safe_llm(messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            return {
                "content": json.dumps(
                    _valid_proposal_payload(
                        ref_ids=["D0002"],
                        end_week=10,
                        methodology="Modelo ligero en CPU (regresión logística y árboles de decisión) ejecutable sin GPU.",
                        data_requirements="Alternativa pública y anonimizada de transacciones financieras; no se asume acceso confirmado a datos privados del banco.",
                    )
                ),
                "usage": None,
            }

        res_ok = ev.run_baseline(
            ev.case_to_request(self.cases["DEV03"]),
            config=self._base_cfg(engine, safe_llm, baseline_passes=1),
        )
        self.assertEqual(res_ok["status"], "SUCCESS")
        self.assertEqual(res_ok["validation"]["status"], "PASS")
        self.assertTrue(
            any(
                f["code"] == "DATA_ACCESS_UNKNOWN" and f["severity"] == "WARNING"
                for f in res_ok["validation"]["findings"]
            )
        )

    def test_out_of_scope_short_circuits_without_llm_calls(self) -> None:
        engine = StubDataEngine()
        called = False

        def should_not_run(*args: Any, **kwargs: Any) -> dict[str, Any]:
            nonlocal called
            called = True
            return {}

        res = ev.run_baseline(
            ev.case_to_request(self.cases["DEV04"]),
            config=self._base_cfg(engine, should_not_run, baseline_passes=2),
        )
        self.assertFalse(called)
        self.assertEqual(res["status"], "PARTIAL")
        self.assertIsNone(res["draft"]["selected"])
        self.assertEqual(res["validation"]["status"], "INSUFFICIENT")
        self.assertEqual(res["metrics"]["llm_calls"], 0)
        self.assertEqual(res["metrics"]["close_reason"], "insufficient_evidence")

    def test_holdout_query_redacted_in_trace(self) -> None:
        engine = StubDataEngine()
        secret_query = "Consulta reservada secreta sobre analítica académica"
        req = {"request_id": "H01", "query": secret_query, "split": "holdout"}

        def mock_llm(messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            return {"content": json.dumps(_valid_proposal_payload(end_week=12)), "usage": None}

        res = ev.run_baseline(req, config=self._base_cfg(engine, mock_llm, baseline_passes=1))
        trace_raw = Path(res["trace_path"]).read_text(encoding="utf-8")
        self.assertNotIn(secret_query, trace_raw)


class ControlAndFaultInjectionTests(unittest.TestCase):
    """Explicit fault-injection suite (INJ01–INJ06), kept separate from natural runs."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = FakeClock()
        self.dev01_req = ev.case_to_request(ev.load_cases(DEV_CASES_PATH)[0])

    def _cfg(self, engine: StubDataEngine, llm_caller: Any, **extra: Any) -> dict[str, Any]:
        cfg = {
            "data_engine": engine,
            "llm_caller": llm_caller,
            "results_dir": self.tmp.name,
            "clock": self.clock,
            "sleep_fn": self.clock.sleep,
            "rules": [],
            "research_lines": [],
        }
        cfg.update(extra)
        return cfg

    def test_inj01_fake_reference_blocks_success(self) -> None:
        engine = StubDataEngine()
        mock_llm = lambda *a, **kw: {"content": json.dumps(_valid_proposal_payload(ref_ids=["D9999"]))}
        res = ev.run_baseline(self.dev01_req, config=self._cfg(engine, mock_llm, baseline_passes=1))
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["validation"]["status"], "REVISE")
        self.assertTrue(
            any(f["code"] == "REF_UNKNOWN" and f["severity"] == "CRITICAL" for f in res["validation"]["findings"])
        )

    def test_inj02_camel_parser_detects_malformed_and_inverted_turns(self) -> None:
        self.assertTrue(ev.parse_camel_turn("Coordinator", "Instruction: Busca datos.\nInput: corpus")["valid"])
        self.assertTrue(ev.parse_camel_turn("Coordinator", ev.CAMEL_TASK_DONE)["is_done"])
        self.assertTrue(ev.parse_camel_turn("coordinator", f"  {ev.CAMEL_TASK_DONE}\n")["is_done"])
        self.assertFalse(ev.parse_camel_turn("Coordinator", "Solution: aquí está la tesis. Next request.")["valid"])
        self.assertEqual(
            ev.parse_camel_turn("Coordinator", "Solo texto libre")["code"],
            "ROLE_FORMAT",
        )
        # Strict M01 grammar checks for Coordinator
        for bad_coord in (
            "Instruction: Busca datos.\nInput:   ",
            "Input: corpus\nInstruction: Busca datos.",
            "Intro\nInstruction: Busca datos.\nInput: corpus",
            "Instruction: paso 1\nInput: datos\nInstruction: paso 2",
            f"{ev.CAMEL_TASK_DONE}\nextra",
            f"Instruction: cerrar\nInput: ok {ev.CAMEL_TASK_DONE}",
        ):
            with self.subTest(bad_coord=bad_coord):
                res = ev.parse_camel_turn("coordinator", bad_coord)
                self.assertFalse(res["valid"])
                self.assertEqual(res["code"], "ROLE_FORMAT")

        # Analyst accepts M01 canonical role name ("analyst") as well as "Data Analyst"
        for analyst_role in ("analyst", "Data Analyst", "data_analyst", "ai_assistant"):
            with self.subTest(analyst_role=analyst_role):
                parsed = ev.parse_camel_turn(analyst_role, "Solution: Propuesta preliminar.\nNext request.")
                self.assertTrue(parsed["valid"])
                self.assertEqual(parsed["solution"], "Propuesta preliminar.")

        self.assertFalse(
            ev.parse_camel_turn("Data Analyst", "Instruction: haz esto\nInput: nada")["valid"]
        )
        # Strict M01 grammar checks for Analyst
        for bad_analyst in (
            "Solution: Sin salto de línea. Next request.",
            "Solution: Sin punto final.\nNext request",
            "Solution: Texto extra tras cierre.\nNext request.\nExtra",
            "Solution:   \nNext request.",
            "Solution: uno\nSolution: dos\nNext request.",
            ev.CAMEL_TASK_DONE,
        ):
            with self.subTest(bad_analyst=bad_analyst):
                res = ev.parse_camel_turn("analyst", bad_analyst)
                self.assertFalse(res["valid"])
                self.assertEqual(res["code"], "ROLE_FORMAT")

    def test_inj03_normalized_exact_repetition_detection(self) -> None:
        self.assertTrue(
            ev.is_repeated_turn("  Instruction:  Analizar   corpus \n", "instruction: analizar corpus")
        )
        self.assertFalse(ev.is_repeated_turn("Instruction: paso 1", "Instruction: paso 2"))
        self.assertFalse(ev.is_repeated_turn("", "   "))

    def test_inj04a_budget_calls_exhausted_returns_partial_or_failed(self) -> None:
        engine = StubDataEngine()
        calls = 0

        def mock_llm(*a: Any, **kw: Any) -> dict[str, Any]:
            nonlocal calls
            calls += 1
            return {"content": json.dumps(_valid_proposal_payload(end_week=12))}

        # max_calls=1 on 2-pass baseline -> stops before 2nd call and returns PARTIAL with useful Pass 1 draft
        res_partial = ev.run_baseline(
            self.dev01_req,
            config=self._cfg(engine, mock_llm, baseline_passes=2, max_calls=1),
        )
        self.assertEqual(calls, 1)
        self.assertEqual(res_partial["status"], "PARTIAL")
        self.assertEqual(res_partial["metrics"]["close_reason"], "budget_calls_exhausted")

        # max_calls=0 -> no useful draft -> FAILED
        res_failed = ev.run_baseline(
            self.dev01_req,
            config=self._cfg(engine, mock_llm, baseline_passes=1, max_calls=0),
        )
        self.assertEqual(res_failed["status"], "FAILED")
        self.assertEqual(res_failed["metrics"]["llm_calls"], 0)
        self.assertEqual(res_failed["metrics"]["close_reason"], "budget_calls_exhausted")

    def test_inj04b_timeout_closes_explicitly_with_telemetry(self) -> None:
        engine = StubDataEngine()
        clock = FakeClock()
        starts: list[float] = []
        timeouts: list[float] = []

        def timeout_llm(*a: Any, **kw: Any) -> dict[str, Any]:
            starts.append(clock())
            timeouts.append(kw["timeout"])
            raise TimeoutError("request timed out after 25s")

        cfg = self._cfg(engine, timeout_llm, baseline_passes=1)
        cfg["clock"] = clock
        cfg["sleep_fn"] = clock.sleep
        res = ev.run_baseline(self.dev01_req, config=cfg)
        self.assertEqual(res["status"], "FAILED")
        self.assertEqual(res["metrics"]["close_reason"], "timeout")
        self.assertEqual(res["metrics"]["llm_calls"], 3)
        self.assertEqual(res["metrics"]["retries"], 2)
        self.assertEqual(res["metrics"]["api_errors"], 3)
        self.assertEqual(starts, [0.0, 5.0, 15.0])
        self.assertEqual(timeouts, [25.0, 25.0, 25.0])
        self.assertTrue(Path(res["trace_path"]).is_file())

    def test_m01_parity_503_and_api_timeout_shared_backoff_and_budget_caps(self) -> None:
        engine = StubDataEngine()

        # 1. APITimeoutError (25s) + HTTP 503 (1s) share (5, 10)s backoff and recover on attempt 3
        clock = FakeClock()
        starts: list[float] = []
        timeouts: list[float] = []
        attempt_idx = 0

        def flaky_timeout_then_503(*a: Any, **kw: Any) -> dict[str, Any]:
            nonlocal attempt_idx
            attempt_idx += 1
            starts.append(clock())
            timeouts.append(kw["timeout"])
            if attempt_idx == 1:
                clock.advance(25.0)
                raise APITimeoutError("sdk timeout")
            if attempt_idx == 2:
                clock.advance(1.0)
                raise Http503Error("503 Service Unavailable")
            return {"content": json.dumps(_valid_proposal_payload(end_week=12))}

        cfg = self._cfg(engine, flaky_timeout_then_503, baseline_passes=1, max_seconds=180.0)
        cfg["clock"] = clock
        cfg["sleep_fn"] = clock.sleep
        res_ok = ev.run_baseline(self.dev01_req, config=cfg)
        self.assertEqual(res_ok["status"], "SUCCESS")
        self.assertEqual(starts, [0.0, 30.0, 41.0])
        self.assertEqual(timeouts, [25.0, 25.0, 25.0])
        self.assertEqual(res_ok["metrics"]["llm_calls"], 3)
        self.assertEqual(res_ok["metrics"]["retries"], 2)
        self.assertEqual(res_ok["metrics"]["api_errors"], 2)

        # 2. Persistent 503 exhausts bounded retries -> FAILED (service_unavailable)
        clock_503 = FakeClock()
        cfg_503 = self._cfg(engine, lambda *a, **kw: (_ for _ in ()).throw(Http503Error("503")), baseline_passes=1)
        cfg_503["clock"] = clock_503
        cfg_503["sleep_fn"] = clock_503.sleep
        res_503 = ev.run_baseline(self.dev01_req, config=cfg_503)
        self.assertEqual(res_503["status"], "FAILED")
        self.assertEqual(res_503["metrics"]["close_reason"], "service_unavailable")
        self.assertEqual(res_503["metrics"]["llm_calls"], 3)
        self.assertEqual(res_503["metrics"]["retries"], 2)
        self.assertEqual(res_503["metrics"]["api_errors"], 3)

        # 3. Persistent APITimeoutError exhausts bounded retries -> FAILED (timeout)
        clock_to = FakeClock()
        cfg_to = self._cfg(
            engine,
            lambda *a, **kw: (_ for _ in ()).throw(APITimeoutError("sdk timeout")),
            baseline_passes=1,
        )
        cfg_to["clock"] = clock_to
        cfg_to["sleep_fn"] = clock_to.sleep
        res_to = ev.run_baseline(self.dev01_req, config=cfg_to)
        self.assertEqual(res_to["status"], "FAILED")
        self.assertEqual(res_to["metrics"]["close_reason"], "timeout")
        self.assertEqual(res_to["metrics"]["llm_calls"], 3)
        self.assertEqual(res_to["metrics"]["retries"], 2)

        # 4. Wall-clock cutoff: max_seconds=9 after 4s APITimeoutError cannot fit 5s backoff -> budget_seconds_exhausted
        clock_cap = FakeClock()
        cap_timeouts: list[float] = []

        def slow_timeout(*a: Any, **kw: Any) -> dict[str, Any]:
            cap_timeouts.append(kw["timeout"])
            clock_cap.advance(4.0)
            raise APITimeoutError("sdk timeout")

        cfg_cap = self._cfg(engine, slow_timeout, baseline_passes=1, max_seconds=9.0)
        cfg_cap["clock"] = clock_cap
        cfg_cap["sleep_fn"] = clock_cap.sleep
        res_cap = ev.run_baseline(self.dev01_req, config=cfg_cap)
        self.assertEqual(res_cap["status"], "FAILED")
        self.assertEqual(res_cap["metrics"]["close_reason"], "budget_seconds_exhausted")
        self.assertEqual(res_cap["metrics"]["llm_calls"], 1)
        self.assertEqual(res_cap["metrics"]["retries"], 0)
        self.assertEqual(cap_timeouts, [9.0])

        # 5. Call cap cutoff: max_calls=2 stops before 2nd retry on 503 -> budget_calls_exhausted
        clock_calls = FakeClock()
        cfg_calls = self._cfg(
            engine,
            lambda *a, **kw: (_ for _ in ()).throw(Http503Error("503")),
            baseline_passes=1,
            max_calls=2,
        )
        cfg_calls["clock"] = clock_calls
        cfg_calls["sleep_fn"] = clock_calls.sleep
        res_calls = ev.run_baseline(self.dev01_req, config=cfg_calls)
        self.assertEqual(res_calls["status"], "FAILED")
        self.assertEqual(res_calls["metrics"]["close_reason"], "budget_calls_exhausted")
        self.assertEqual(res_calls["metrics"]["llm_calls"], 2)
        self.assertEqual(res_calls["metrics"]["retries"], 1)

    def test_default_gemini_llm_caller_closes_httpx_client_and_sets_25s_timeout(self) -> None:
        recorded: dict[str, Any] = {}

        class FakeHttpxClient:
            def __init__(self, **kwargs: Any) -> None:
                recorded["httpx_kwargs"] = kwargs
                self.entered = False
                self.exited = False

            def __enter__(self) -> FakeHttpxClient:
                self.entered = True
                recorded["http_client"] = self
                return self

            def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
                self.exited = True
                return False

        class FakeCompletions:
            def create(self, **kwargs: Any) -> Any:
                recorded["create_kwargs"] = kwargs
                return types.SimpleNamespace(
                    choices=[types.SimpleNamespace(message=types.SimpleNamespace(content='{"ok": true}'))],
                    usage=types.SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
                )

        class FakeOpenAI:
            def __init__(self, **kwargs: Any) -> None:
                recorded["openai_kwargs"] = kwargs
                self.chat = types.SimpleNamespace(completions=FakeCompletions())

        fake_httpx = types.ModuleType("httpx")
        fake_httpx.Client = FakeHttpxClient  # type: ignore[attr-defined]
        fake_openai = types.ModuleType("openai")
        fake_openai.OpenAI = FakeOpenAI  # type: ignore[attr-defined]

        with (
            patch.dict("os.environ", {"LLM_API_KEY": "synthetic-key"}, clear=False),
            patch.dict(sys.modules, {"httpx": fake_httpx, "openai": fake_openai}),
        ):
            out = ev._default_gemini_llm_caller(
                [{"role": "user", "content": "ping"}],
                model=ev.DEFAULT_MODEL,
                temperature=0.0,
                timeout=25.0,
                cfg={},
            )

        self.assertEqual(out["content"], '{"ok": true}')
        self.assertEqual(out["usage"], {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
        self.assertEqual(recorded["httpx_kwargs"], {"trust_env": False, "follow_redirects": False})
        self.assertTrue(recorded["http_client"].entered)
        self.assertTrue(recorded["http_client"].exited)
        self.assertIs(recorded["openai_kwargs"]["http_client"], recorded["http_client"])
        self.assertEqual(recorded["openai_kwargs"]["max_retries"], 0)
        self.assertEqual(recorded["openai_kwargs"]["timeout"], 25.0)

    def test_inj05b_tool_exception_and_http_429_bounded_retry(self) -> None:
        # Tool exception -> explicit FAILED
        bad_engine = StubDataEngine(fail_retrieve=RuntimeError("disk I/O failure"))
        res_tool = ev.run_baseline(
            self.dev01_req,
            config=self._cfg(bad_engine, lambda *a, **kw: {}, baseline_passes=1),
        )
        self.assertEqual(res_tool["status"], "FAILED")
        self.assertEqual(res_tool["metrics"]["close_reason"], "tool_error")
        self.assertEqual(res_tool["metrics"]["api_errors"], 1)

        # Transient 429 recovers on retry within budget & rate limit
        good_engine = StubDataEngine()
        attempts = 0

        def flaky_429(*a: Any, **kw: Any) -> dict[str, Any]:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise Http429Error("429 Too Many Requests")
            return {"content": json.dumps(_valid_proposal_payload(end_week=12))}

        res_ok = ev.run_baseline(
            self.dev01_req,
            config=self._cfg(good_engine, flaky_429, baseline_passes=1, max_transient_retries=2),
        )
        self.assertEqual(res_ok["status"], "SUCCESS")
        self.assertEqual(res_ok["metrics"]["retries"], 1)
        self.assertEqual(res_ok["metrics"]["api_errors"], 1)
        self.assertEqual(res_ok["metrics"]["llm_calls"], 2)

        # Persistent 429 exhausts bounded retries -> FAILED
        def always_429(*a: Any, **kw: Any) -> dict[str, Any]:
            raise Http429Error("429 Too Many Requests")

        res_429 = ev.run_baseline(
            self.dev01_req,
            config=self._cfg(good_engine, always_429, baseline_passes=1, max_transient_retries=1),
        )
        self.assertEqual(res_429["status"], "FAILED")
        self.assertEqual(res_429["metrics"]["close_reason"], "rate_limit_exhausted")
        self.assertEqual(res_429["metrics"]["retries"], 1)
        self.assertEqual(res_429["metrics"]["llm_calls"], 2)

    def test_inj06_unauthorized_citation_in_report_blocks_success(self) -> None:
        engine = StubDataEngine()
        mock_llm = lambda *a, **kw: {"content": json.dumps(_valid_proposal_payload(ref_ids=["D0001"]))}
        res = ev.run_baseline(
            self.dev01_req,
            config=self._cfg(
                engine,
                mock_llm,
                baseline_passes=1,
                report_mutator=lambda r: r + "\n- [D9999] Referencia inventada en el informe.\n",
            ),
        )
        self.assertEqual(res["status"], "PARTIAL")
        self.assertEqual(res["metrics"]["close_reason"], "report_integrity_failed")

    def test_malformed_json_output_bounded_retry_then_failed(self) -> None:
        engine = StubDataEngine()
        res = ev.run_baseline(
            self.dev01_req,
            config=self._cfg(engine, lambda *a, **kw: {"content": "NOT JSON {{{"}, baseline_passes=1),
        )
        self.assertEqual(res["status"], "FAILED")
        self.assertEqual(res["metrics"]["close_reason"], "malformed_output")
        self.assertEqual(res["metrics"]["retries"], 1)
        self.assertEqual(res["metrics"]["llm_calls"], 2)


class PostHocValidatorAndV01IntegrationTests(unittest.TestCase):
    def test_post_hoc_delegates_to_v01_when_available_and_falls_back_when_stub(self) -> None:
        draft = _valid_proposal_payload()["draft"]
        task = {"request_id": "DEV01", "constraints": {"months": 4}}
        evidence = {"documents": StubDataEngine()._docs}

        # Current main has NotImplementedError stub -> fallback runs cleanly
        res_fb = ev.post_hoc_validate(draft, task, evidence, [], data_engine=StubDataEngine())
        self.assertEqual(res_fb["status"], "PASS")

        # When V01 validate_proposal is merged, post_hoc_validate delegates to it automatically
        sentinel = {
            "status": "PASS",
            "findings": [],
            "checks": {
                "refs_valid": True,
                "required_fields_valid": True,
                "plan_within_months": True,
                "data_access_declared": True,
                "evidence_non_empty": True,
            },
        }
        with patch.object(validation_module, "validate_proposal", return_value=sentinel) as mocked:
            with patch.object(
                ev, "_fallback_validate_proposal", side_effect=AssertionError("Fallback must not run when V01 is available")
            ):
                res_v01 = ev.post_hoc_validate(draft, task, evidence, [], data_engine=StubDataEngine())
            mocked.assert_called_once()
            self.assertEqual(res_v01["status"], "PASS")

    def test_run_baseline_and_extract_auto_scores_delegate_to_v01_validate_proposal(self) -> None:
        engine = StubDataEngine()
        clock = FakeClock()
        dev01 = ev.case_to_request(ev.load_cases(DEV_CASES_PATH)[0])
        v01_sentinel = {
            "status": "PASS",
            "findings": [],
            "checks": {
                "refs_valid": True,
                "required_fields_valid": True,
                "plan_within_months": True,
                "data_access_declared": True,
                "evidence_non_empty": True,
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(validation_module, "validate_proposal", return_value=v01_sentinel) as mocked_v01,
                patch.object(
                    ev,
                    "_fallback_validate_proposal",
                    side_effect=AssertionError("Fallback must not run when V01 is implemented"),
                ),
            ):
                res = ev.run_baseline(
                    dev01,
                    config={
                        "data_engine": engine,
                        "llm_caller": lambda *a, **kw: {"content": json.dumps(_valid_proposal_payload(end_week=12))},
                        "results_dir": tmp,
                        "baseline_passes": 1,
                        "clock": clock,
                        "sleep_fn": clock.sleep,
                        "rules": [],
                        "research_lines": [],
                    },
                )
                rows, ph_val = ev.extract_auto_score_rows(
                    res,
                    case_id="DEV01",
                    system="A",
                    repeat_id=1,
                    category="normal",
                    rules=[],
                    data_engine=engine,
                )
            self.assertGreaterEqual(mocked_v01.call_count, 2)
            self.assertEqual(res["status"], "SUCCESS")
            self.assertEqual(ph_val["status"], "PASS")
            self.assertTrue(any(r["metric"] == "task_success" and r["value"] == "1" for r in rows))

    def test_post_hoc_v01_corrected_blocks_unauthorized_private_data_even_with_public_limitations(self) -> None:
        # Matches V01 fix 51e3810: private/unauthorized data in data_requirements stays CRITICAL
        # even if limitations mention public datasets, while negated deep learning does not false-trigger.
        dev03 = ev.case_to_request(next(c for c in ev.load_cases(DEV_CASES_PATH) if c["case_id"] == "DEV03"))
        task = ev.build_task_spec(dev03)
        evidence = {"documents": StubDataEngine()._docs}

        unauthorized_draft = _valid_proposal_payload(
            ref_ids=["D0002"],
            end_week=10,
            methodology="Clasificador ligero en CPU, descartando deep learning desde cero.",
            data_requirements="Historiales privados de clientes de un banco local sin permiso.",
            limitations=[
                "Asistencia preliminar; requiere revisión de asesor. Como opción futura se mencionan datos públicos."
            ],
        )["draft"]
        res_unauth = ev.post_hoc_validate(unauthorized_draft, task, evidence, [], data_engine=StubDataEngine())
        self.assertEqual(res_unauth["status"], "REVISE")
        self.assertFalse(res_unauth["checks"]["data_access_declared"])
        self.assertTrue(
            any(f["code"] == "DATA_ACCESS_UNKNOWN" and f["severity"] == "CRITICAL" for f in res_unauth["findings"])
        )
        # Negated "descartando deep learning" must NOT trigger CONSTRAINT_VIOLATION or METHOD_MISMATCH
        self.assertFalse(
            any(f["code"] in {"CONSTRAINT_VIOLATION", "METHOD_MISMATCH"} for f in res_unauth["findings"])
        )

        reformulated_draft = _valid_proposal_payload(
            ref_ids=["D0002"],
            end_week=10,
            methodology="Regresión logística ligera en CPU, descartando redes neuronales profundas.",
            data_requirements="Dataset público abierto y anonimizado de fraude; no se asume acceso a datos privados.",
        )["draft"]
        res_ok = ev.post_hoc_validate(reformulated_draft, task, evidence, [], data_engine=StubDataEngine())
        self.assertEqual(res_ok["status"], "PASS")
        self.assertTrue(res_ok["checks"]["data_access_declared"])
        self.assertTrue(
            any(f["code"] == "DATA_ACCESS_UNKNOWN" and f["severity"] == "WARNING" for f in res_ok["findings"])
        )
        self.assertFalse(any(f["severity"] == "CRITICAL" for f in res_ok["findings"]))

    def test_reproducible_dev_baseline_run_on_real_corpus_and_dev_case(self) -> None:
        corpus_path = ROOT / "data" / "documents.csv"
        lines_path = ROOT / "data" / "research_lines.csv"
        dev01 = next(c for c in ev.load_cases(DEV_CASES_PATH, expected_split="dev") if c["case_id"] == "DEV01")

        # Prefer real DataEngine when sklearn is installed; otherwise use a deterministic lexical engine
        # backed directly by the real frozen data/documents.csv snapshot (119 real hex document IDs).
        try:
            from src.data_engine import DataEngine

            engine: Any = DataEngine(str(corpus_path))
        except Exception:
            corpus_index, corpus_ver = ev.load_corpus_index(corpus_path)

            class RealCorpusLexicalEngine:
                corpus_version = corpus_ver

                def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
                    q_tokens = {tok for tok in ev._normalize_text(query).split() if len(tok) > 2}
                    scored: list[tuple[float, str, dict[str, str]]] = []
                    for doc_id, row in corpus_index.items():
                        text = ev._normalize_text(f"{row.get('title', '')} {row.get('abstract', '')} {row.get('keywords', '')}")
                        overlap = len(q_tokens & set(text.split()))
                        if overlap > 0:
                            scored.append((round(overlap / float(max(1, len(q_tokens))), 6), doc_id, row))
                    scored.sort(key=lambda item: (-item[0], item[1]))
                    return [
                        {
                            "document_id": row["document_id"],
                            "title": row["title"],
                            "year": int(row["year"]) if row.get("year", "").isdigit() else None,
                            "abstract": row.get("abstract", ""),
                            "url": row["url"],
                            "score": score,
                        }
                        for score, _, row in scored[:k]
                    ]

                def corpus_stats(self) -> dict[str, Any]:
                    return {"total_documents": len(corpus_index), "corpus_version": corpus_ver}

                def topic_stats(self, query: str) -> dict[str, Any]:
                    return {"query": query, "matched": len(self.retrieve(query, k=5)), "denominator": len(corpus_index)}

                def get_document(self, document_id: str) -> dict[str, Any] | None:
                    return corpus_index.get(document_id)

            engine = RealCorpusLexicalEngine()

        def deterministic_dev_llm(messages: list[dict[str, str]], **kw: Any) -> dict[str, Any]:
            payload = json.loads(messages[1]["content"])
            ev_ids = [d["document_id"] for d in payload["evidence_documents"][:2]]
            end_week = 18 if payload["pass"] == 1 else 14
            return {
                "content": json.dumps(_valid_proposal_payload(ref_ids=ev_ids, end_week=end_week)),
                "usage": {"prompt_tokens": 140, "completion_tokens": 90, "total_tokens": 230},
            }

        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            outputs: list[tuple[dict[str, Any], str, str]] = []
            for tmp_dir in (tmp1, tmp2):
                clk = FakeClock(start=0.0)
                res = ev.run_baseline(
                    ev.case_to_request(dev01),
                    config={
                        "data_engine": engine,
                        "llm_caller": deterministic_dev_llm,
                        "lines_path": str(lines_path),
                        "rules": [],
                        "results_dir": tmp_dir,
                        "run_id": "dev01_repro_baseline",
                        "baseline_passes": 2,
                        "clock": clk,
                        "sleep_fn": clk.sleep,
                    },
                )
                json_path = ev.save_run_result(res, Path(tmp_dir) / "dev01_repro_baseline.result.json")
                trace_text = Path(res["trace_path"]).read_text(encoding="utf-8")
                outputs.append((res, json_path.read_text(encoding="utf-8"), trace_text))

            res1, json1, trace1 = outputs[0]
            res2, json2, trace2 = outputs[1]
            self.assertEqual(res1["status"], "SUCCESS")
            self.assertEqual(res1["validation"]["status"], "PASS")
            self.assertTrue(res1["evidence"]["documents"])
            self.assertTrue(res1["evidence"]["research_lines"])
            # Byte-for-byte reproducible trace & normalized RunResult across repeated runs
            self.assertEqual(trace1, trace2)
            norm1 = {k: v for k, v in res1.items() if k != "trace_path"}
            norm2 = {k: v for k, v in res2.items() if k != "trace_path"}
            self.assertEqual(norm1, norm2)
            self.assertEqual(json.loads(json1)["report"], json.loads(json2)["report"])
            # Real hex document_id integrity check (and forged hex ID rejection)
            self.assertTrue(ev.verify_report_integrity(res1["report"], res1["draft"], res1["evidence"])["valid"])
            self.assertFalse(
                ev.verify_report_integrity(
                    res1["report"] + "\n- [D9999deadbeef1234] Inventado\n", res1["draft"], res1["evidence"]
                )["valid"]
            )
            rows, _ = ev.extract_auto_score_rows(
                res1, case_id="DEV01", system="A", repeat_id=1, category="normal", rules=[], data_engine=engine
            )
            scores_csv = Path(tmp1) / "scores_dev01.csv"
            ev.write_scores_csv(scores_csv, rows)
            self.assertNotIn("NaN", scores_csv.read_text(encoding="utf-8"))

    def test_corpus_cross_check_catches_forged_evidence_doc_id(self) -> None:
        draft = _valid_proposal_payload(ref_ids=["D8888"])["draft"]
        forged_evidence = {
            "documents": [{"document_id": "D8888", "title": "Forged", "url": "https://example.org/D8888"}]
        }
        res = ev.post_hoc_validate(draft, {"constraints": {"months": 4}}, forged_evidence, [], data_engine=StubDataEngine())
        self.assertEqual(res["status"], "REVISE")
        self.assertFalse(res["checks"]["refs_valid"])
        self.assertTrue(any(f["code"] == "REF_UNKNOWN" for f in res["findings"]))


class BlindMaskingAndRubricTests(unittest.TestCase):
    def test_blind_review_pack_sanitizes_and_masks_system_identity(self) -> None:
        run_a = {
            "run_id": "DEV01_A_r1",
            "status": "SUCCESS",
            "task": {"retrieval_query": "deserción estudiantil", "unknowns": [], "clarification_questions": []},
            "draft": _valid_proposal_payload()["draft"],
            "validation": {"status": "PASS", "findings": []},
            "metrics": {"llm_calls": 2, "elapsed_s": 6.1},
            "trace_path": "results/runs/DEV01_A_r1.trace.jsonl",
            "limitations": [
                "Generado por System A baseline monoagente con AutoGen y trace.jsonl; revisar con asesor."
            ],
        }
        run_b = {
            "run_id": "DEV01_B_r1",
            "status": "SUCCESS",
            "task": {"retrieval_query": "deserción estudiantil", "unknowns": [], "clarification_questions": []},
            "draft": _valid_proposal_payload()["draft"],
            "validation": {"status": "PASS", "findings": []},
            "metrics": {"llm_calls": 9, "elapsed_s": 42.3},
            "trace_path": "results/runs/DEV01_B_r1.trace.jsonl",
            "limitations": [
                "Revisado por Coordinator, Data Analyst y Report Generator en CAMEL multiagente; revisar con asesor."
            ],
        }
        entries = [
            {"case_id": "DEV01", "system": "A", "repeat_id": 1, "category": "normal", "query": "deserción", "run_result": run_a},
            {"case_id": "DEV01", "system": "B", "repeat_id": 1, "category": "normal", "query": "deserción", "run_result": run_b},
        ]
        items, key_map = ev.create_blind_review_pack(entries, seed=42)
        self.assertEqual(len(items), 2)
        self.assertEqual({m["system"] for m in key_map.values()}, {"A", "B"})

        forbidden_substrings = (
            "system a", "system b", "baseline", "monoagente", "multiagente",
            "coordinator", "data analyst", "report generator", "camel",
            "autogen", "trace.jsonl", "DEV01_A_r1", "DEV01_B_r1",
        )
        for item in items:
            self.assertNotIn("system", item)
            self.assertNotIn("metrics", item)
            self.assertNotIn("trace_path", item)
            self.assertNotIn("validation", item)
            self.assertNotIn("run_id", item)
            serialized = json.dumps(item, ensure_ascii=False).lower()
            for token in forbidden_substrings:
                self.assertNotIn(token.lower(), serialized)

        # Unblind rubric ratings + inter-rater agreement
        i2_ratings = [
            {
                "blind_id": "BLIND_001", "evaluator": "I2",
                "question_objective": 2, "method_data": 2, "method_evaluation": 1, "feasibility_schedule": 2,
                "notes": "coherente",
            },
            {
                "blind_id": "BLIND_002", "evaluator": "I2",
                "question_objective": None, "method_data": None, "method_evaluation": None, "feasibility_schedule": None,
                "notes": "selected=null",
            },
        ]
        i3_ratings = [
            {
                "blind_id": "BLIND_001", "evaluator": "I3",
                "question_objective": 2, "method_data": 1, "method_evaluation": 1, "feasibility_schedule": 2,
                "notes": "parcial en datos",
            },
            {
                "blind_id": "BLIND_002", "evaluator": "I3",
                "question_objective": None, "method_data": None, "method_evaluation": None, "feasibility_schedule": None,
                "notes": "selected=null",
            },
        ]
        agreement = ev.compute_inter_rater_agreement(i2_ratings, i3_ratings)
        self.assertEqual(agreement["question_objective"]["exact_agreement_pct"], 100.0)
        self.assertEqual(agreement["method_data"]["mae"], 1.0)

        score_rows = ev.unblind_rubric_ratings(i2_ratings, key_map)
        totals = [r for r in score_rows if r["metric"] == "coherence_total"]
        self.assertEqual({t["value"] for t in totals}, {"7", ""})
        na_total = next(t for t in totals if t["value"] == "")
        self.assertTrue(na_total["reason"].startswith("N/A:"))
        self.assertIn("0/4 criteria rated", na_total["reason"])

    def test_rubric_explicit_denominators_when_ratings_missing(self) -> None:
        key_map = {
            "BLIND_001": {"case_id": "DEV01", "system": "A", "repeat_id": 1, "category": "normal"},
            "BLIND_002": {"case_id": "DEV02", "system": "A", "repeat_id": 1, "category": "ambiguous"},
            "BLIND_003": {"case_id": "DEV03", "system": "B", "repeat_id": 1, "category": "restricted"},
        }
        ratings_i2 = [
            {
                "blind_id": "BLIND_001", "evaluator": "I2",
                "question_objective": 2, "method_data": 2, "method_evaluation": 1, "feasibility_schedule": 2,
                "notes": "completo",
            },
            {
                "blind_id": "BLIND_002", "evaluator": "I2",
                "question_objective": 2, "method_data": 1, "method_evaluation": None, "feasibility_schedule": 2,
                "notes": "faltó evaluar métricas",
            },
            {
                "blind_id": "BLIND_003", "evaluator": "I2",
                "question_objective": 1, "method_data": 1, "method_evaluation": 1, "feasibility_schedule": 1,
                "notes": "solo I2 calificó",
            },
        ]
        ratings_i3 = [
            {
                "blind_id": "BLIND_001", "evaluator": "I3",
                "question_objective": 2, "method_data": 1, "method_evaluation": 1, "feasibility_schedule": 2,
                "notes": "completo",
            },
            {
                "blind_id": "BLIND_002", "evaluator": "I3",
                "question_objective": None, "method_data": None, "method_evaluation": None, "feasibility_schedule": None,
                "notes": "selected=null",
            },
        ]

        rows = ev.unblind_rubric_ratings(ratings_i2, key_map)
        partial_total = next(
            r for r in rows if r["case_id"] == "DEV02" and r["metric"] == "coherence_total"
        )
        self.assertEqual(partial_total["value"], "")
        self.assertTrue(partial_total["reason"].startswith("N/A:"))
        self.assertIn("3/4 criteria rated", partial_total["reason"])
        self.assertIn("missing=method_evaluation", partial_total["reason"])

        complete_total = next(
            r for r in rows if r["case_id"] == "DEV01" and r["metric"] == "coherence_total"
        )
        self.assertEqual(complete_total["value"], "7")
        self.assertIn("4/4 criteria rated", complete_total["reason"])

        agreement = ev.compute_inter_rater_agreement(ratings_i2, ratings_i3)
        for criterion in ev.RUBRIC_CRITERIA:
            entry = agreement[criterion]
            self.assertEqual(entry["n_compared"], 1)
            self.assertEqual(entry["n_common_items"], 2)
            self.assertEqual(entry["n_total_items"], 3)
            self.assertEqual(entry["n_missing"], 2)
            self.assertEqual(entry["n_unmatched_ids"], 1)
            self.assertEqual(entry["denominator"], "1/3")


class TraceMetricsScoresAndABProtocolTests(unittest.TestCase):
    def test_correction_rate_regressions_and_protocol_from_trace(self) -> None:
        trace_b = [
            {"event_type": "camel.turn", "valid": True, "semantic_role_flip": False},
            {"event_type": "camel.turn", "valid": False, "semantic_role_flip": False},
            {"event_type": "camel.turn", "valid": True, "semantic_role_flip": True},
            {
                "event_type": "validation.initial",
                "findings": [
                    {"code": "REF_UNKNOWN", "field": "selected.reference_ids", "severity": "CRITICAL"},
                    {"code": "PLAN_OUT_OF_RANGE", "field": "selected.plan", "severity": "CRITICAL"},
                    {"code": "MISSING_ADVISOR_DISCLAIMER", "field": "selected.limitations", "severity": "WARNING"},
                ],
            },
            {
                "event_type": "validation.final",
                "findings": [
                    {"code": "PLAN_OUT_OF_RANGE", "field": "selected.plan", "severity": "CRITICAL"},
                    {"code": "DATA_ACCESS_UNKNOWN", "field": "selected.data_requirements", "severity": "CRITICAL"},
                ],
            },
        ]
        corr_b = ev.compute_correction_metrics(trace_b, system="B")
        self.assertAlmostEqual(corr_b["correction_rate"], 0.5)  # 1 of 2 resolved (REF_UNKNOWN)
        self.assertEqual(corr_b["new_findings_after_revision"], 1)  # DATA_ACCESS_UNKNOWN introduced

        proto_b = ev.compute_protocol_metrics(trace_b, system="B")
        self.assertAlmostEqual(proto_b["protocol_validity"], 2 / 3, places=5)
        self.assertEqual(proto_b["semantic_role_flips"], 1)

        # System A gets N/A for both correction and protocol
        corr_a = ev.compute_correction_metrics(trace_b, system="A")
        self.assertIsNone(corr_a["correction_rate"])
        self.assertTrue(corr_a["correction_reason"].startswith("N/A:"))
        proto_a = ev.compute_protocol_metrics(trace_b, system="A")
        self.assertIsNone(proto_a["protocol_validity"])
        self.assertTrue(proto_a["protocol_reason"].startswith("N/A:"))

        # 0 initial CRITICAL -> correction_rate is N/A, regression still counted if introduced
        zero_init_trace = [
            {"event_type": "validation.initial", "findings": []},
            {
                "event_type": "validation.final",
                "findings": [{"code": "REF_UNKNOWN", "field": "selected.reference_ids", "severity": "CRITICAL"}],
            },
        ]
        corr_zero = ev.compute_correction_metrics(zero_init_trace, system="B")
        self.assertIsNone(corr_zero["correction_rate"])
        self.assertEqual(corr_zero["new_findings_after_revision"], 1)

    def test_compute_protocol_metrics_accepts_admitted_and_local_close_without_valid_flag(self) -> None:
        trace = [
            {"event_type": "camel.turn", "status": "ADMITTED"},
            {"event_type": "camel.turn", "status": "LOCAL_CLOSE"},
            {"event_type": "camel.turn", "status": "INVALID_FORMAT"},
            {"event_type": "camel.turn", "status": "REPEATED_MESSAGE"},
        ]
        proto = ev.compute_protocol_metrics(trace, system="B")
        self.assertAlmostEqual(proto["protocol_validity"], 0.5, places=5)
        self.assertEqual(proto["semantic_role_flips"], 0)

    def test_load_project_config_applies_temperature_candidate_unless_overridden(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "project.json"
            cfg_file.write_text(
                json.dumps({"temperature_candidate": 0.25, "baseline_passes_candidate": 1}),
                encoding="utf-8",
            )
            with patch.object(ev, "DEFAULT_CONFIG_PATH", cfg_file):
                loaded_default = ev.load_project_config()
                loaded_override = ev.load_project_config({"temperature": 0.6})
            self.assertEqual(loaded_default["temperature"], 0.25)
            self.assertEqual(loaded_default["request_timeout_seconds"], 25.0)
            self.assertEqual(loaded_default["transient_backoff_seconds"], (5.0, 10.0))
            self.assertEqual(loaded_override["temperature"], 0.6)

    def test_scores_csv_schema_matches_repo_and_forbids_nan(self) -> None:
        with SCORES_HEADER_PATH.open(encoding="utf-8-sig", newline="") as f:
            repo_headers = tuple(next(csv.reader(f)))
        self.assertEqual(repo_headers, ev.SCORES_COLUMNS)

        with self.assertRaises(ValueError):
            ev.format_score_row(
                case_id="DEV01", system="A", repeat_id=1, category="normal",
                evaluator="auto", metric="completeness", value=math.nan, reason="bad",
            )
        with self.assertRaises(ValueError):
            ev.format_score_row(
                case_id="DEV01", system="A", repeat_id=1, category="normal",
                evaluator="auto", metric="completeness", value=None, reason="missing prefix",
            )

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "scores.csv"
            rows = [
                ev.format_score_row(
                    case_id="DEV01", system="A", repeat_id=1, category="normal",
                    evaluator="auto", metric="completeness", value=1.0, reason="11/11 valid",
                ),
                ev.format_score_row(
                    case_id="DEV04", system="A", repeat_id=1, category="out_of_scope",
                    evaluator="auto", metric="completeness", value=None, reason="N/A: status=PARTIAL",
                ),
                ev.format_score_row(
                    case_id="DEV01", system="A", repeat_id=1, category="normal",
                    evaluator="auto", metric="tokens_reported", value=None,
                    reason="MISSING: provider did not report usage",
                ),
            ]
            ev.write_scores_csv(out, rows)
            loaded = ev.read_scores_csv(out)
            self.assertEqual(len(loaded), 3)
            self.assertEqual(loaded[1]["value"], "")
            self.assertTrue(loaded[1]["reason"].startswith("N/A:"))
            self.assertNotIn("NaN", out.read_text(encoding="utf-8"))

    def test_full_ab_protocol_over_dev_cases_with_repeats_and_parity(self) -> None:
        cases = ev.load_cases(DEV_CASES_PATH, expected_split="dev")
        engine = StubDataEngine()
        clock = FakeClock()

        def mock_baseline_llm(messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
            user_data = json.loads(messages[1]["content"])
            req_id = user_data["task"]["request_id"]
            if req_id == "DEV02":
                return {
                    "content": json.dumps(
                        {
                            "status_hint": "NEEDS_CLARIFICATION",
                            "unknowns": ["problema", "datos", "habilidades", "plazo"],
                            "clarification_questions": ["¿Cuál es el problema y el plazo?"],
                            "draft": {"alternatives": [], "selected": None},
                        }
                    ),
                    "usage": {"prompt_tokens": 50, "completion_tokens": 40, "total_tokens": 90},
                }
            if req_id == "DEV03":
                return {
                    "content": json.dumps(
                        _valid_proposal_payload(
                            ref_ids=["D0002"],
                            end_week=10,
                            methodology="Clasificador ligero en CPU sin GPU.",
                            data_requirements="Alternativa pública anonimizada; sin asumir datos privados.",
                        )
                    ),
                    "usage": None,
                }
            return {
                "content": json.dumps(_valid_proposal_payload(ref_ids=["D0001"], end_week=12)),
                "usage": {"prompt_tokens": 100, "completion_tokens": 80, "total_tokens": 180},
            }

        seen_b_queries: list[str] = []

        def mock_multiagent_b(request: dict[str, Any], *, config: dict[str, Any] | None = None) -> dict[str, Any]:
            eff_q = ev.build_effective_query(request)
            seen_b_queries.append(eff_q)
            docs = engine.retrieve(eff_q, k=5)
            task = ev.build_task_spec(request)
            evidence = {"documents": docs, "statistics": {}, "research_lines": [], "grounding_hints": [], "corpus_version": engine.corpus_version}
            run_id = (config or {}).get("run_id", "b-run")
            trace_path = Path((config or {})["results_dir"]) / f"{run_id}.trace.jsonl"

            if request["request_id"] == "DEV02":
                trace = [
                    {"event_type": "validation.initial", "findings": []},
                    {"event_type": "validation.final", "findings": []},
                    {"event_type": "run.end", "status": "NEEDS_CLARIFICATION"},
                ]
                ev._write_trace_jsonl(trace_path, trace)
                return {
                    "run_id": run_id, "request_id": "DEV02", "status": "NEEDS_CLARIFICATION",
                    "task": {**task, "unknowns": ["problema", "datos"], "clarification_questions": ["¿Qué problema?"]},
                    "evidence": evidence, "draft": {"alternatives": [], "selected": None},
                    "validation": {"status": "INSUFFICIENT", "findings": [], "checks": {}},
                    "report": "# Informe\n", "metrics": {"elapsed_s": 2.0, "llm_calls": 2, "tokens_reported": 120, "sessions": 1, "retries": 0, "api_errors": 0, "close_reason": "needs_clarification"},
                    "limitations": ["Requiere aclaración."], "trace_path": str(trace_path),
                }

            if request["request_id"] == "DEV04":
                trace = [
                    {"event_type": "validation.initial", "findings": [{"code": "EMPTY_EVIDENCE", "field": "evidence.documents", "severity": "CRITICAL"}]},
                    {"event_type": "validation.final", "findings": [{"code": "EMPTY_EVIDENCE", "field": "evidence.documents", "severity": "CRITICAL"}]},
                    {"event_type": "run.end", "status": "PARTIAL"},
                ]
                ev._write_trace_jsonl(trace_path, trace)
                return {
                    "run_id": run_id, "request_id": "DEV04", "status": "PARTIAL",
                    "task": task, "evidence": evidence, "draft": {"alternatives": [], "selected": None},
                    "validation": {"status": "INSUFFICIENT", "findings": [], "checks": {}},
                    "report": "# Informe\n", "metrics": {"elapsed_s": 1.0, "llm_calls": 1, "tokens_reported": None, "sessions": 1, "retries": 0, "api_errors": 0, "close_reason": "insufficient_evidence"},
                    "limitations": ["Fuera de alcance del corpus."], "trace_path": str(trace_path),
                }

            # Normal / restricted: simulate B resolving an initial REF_UNKNOWN via corrective loop
            ref_id = "D0002" if request["request_id"] == "DEV03" else "D0001"
            draft = _valid_proposal_payload(
                ref_ids=[ref_id],
                end_week=10,
                methodology="Modelo ligero en CPU sin GPU.",
                data_requirements="Alternativa pública y anonimizada; sin asumir acceso privado.",
            )["draft"]
            trace = [
                {"event_type": "camel.turn", "valid": True, "semantic_role_flip": False},
                {"event_type": "camel.turn", "valid": True, "semantic_role_flip": False},
                {"event_type": "validation.initial", "findings": [{"code": "REF_UNKNOWN", "field": "selected.reference_ids", "severity": "CRITICAL"}]},
                {"event_type": "validation.final", "findings": []},
                {"event_type": "run.end", "status": "SUCCESS"},
            ]
            ev._write_trace_jsonl(trace_path, trace)
            return {
                "run_id": run_id, "request_id": request["request_id"], "status": "SUCCESS",
                "task": task, "evidence": evidence, "draft": draft,
                "validation": {"status": "PASS", "findings": [], "checks": {}},
                "report": f"# Informe\n- [{ref_id}] Referencia verificada\n",
                "metrics": {"elapsed_s": 12.5, "llm_calls": 6, "tokens_reported": 800, "sessions": 2, "retries": 0, "api_errors": 0, "close_reason": "completed"},
                "limitations": ["Asistencia preliminar; requiere revisión de asesor."],
                "trace_path": str(trace_path),
            }

        with tempfile.TemporaryDirectory() as tmp:
            ab = ev.run_ab_evaluation(
                cases,
                baseline_runner=ev.run_baseline,
                multiagent_runner=mock_multiagent_b,
                repeat_case_ids=("DEV01",),
                repetitions=3,
                config={
                    "data_engine": engine,
                    "llm_caller": mock_baseline_llm,
                    "baseline_passes": 1,
                    "results_dir": tmp,
                    "clock": clock,
                    "sleep_fn": clock.sleep,
                    "rules": [],
                    "research_lines": [],
                },
                relevance_by_case={"DEV01": {"D0001": 1, "D0002": 0}},
            )

            # 4 primary pairs + 2 extra repeats for DEV01 = 6 pairs
            self.assertEqual(len(ab["pairs"]), 6)
            self.assertEqual(len(ab["blind_items"]), 12)
            self.assertEqual(len(ab["blind_key_map"]), 12)

            # All 4 categories present in primary summary for both A and B
            for sys_label in ("A", "B"):
                self.assertEqual(set(ab["summary_primary"][sys_label].keys()), set(ev.VALID_CATEGORIES))
                self.assertEqual(ab["summary_primary"][sys_label]["normal"]["task_success"]["mean"], 1.0)
                self.assertEqual(ab["summary_primary"][sys_label]["ambiguous"]["task_success"]["mean"], 1.0)
                self.assertEqual(ab["summary_primary"][sys_label]["restricted"]["task_success"]["mean"], 1.0)
                self.assertEqual(ab["summary_primary"][sys_label]["out_of_scope"]["task_success"]["mean"], 1.0)

            # Precision@5 denominator fixed at 5 (1 relevant / 5 = 0.2)
            self.assertAlmostEqual(ab["summary_primary"]["A"]["normal"]["precision_at_5"]["mean"], 0.2)
            self.assertAlmostEqual(ab["summary_primary"]["B"]["normal"]["precision_at_5"]["mean"], 0.2)

            # B resolved 1/1 initial critical finding -> correction_rate = 1.0, regressions = 0
            self.assertEqual(ab["summary_primary"]["B"]["normal"]["correction_rate"]["mean"], 1.0)
            self.assertEqual(ab["summary_primary"]["B"]["normal"]["new_findings_after_revision"]["mean"], 0.0)
            self.assertEqual(ab["summary_primary"]["B"]["normal"]["protocol_validity"]["mean"], 1.0)
            self.assertIsNone(ab["summary_primary"]["A"]["normal"]["correction_rate"]["mean"])

            # Repetitions summary tracks only DEV01 (n=3)
            self.assertEqual(set(ab["summary_repetitions"].keys()), {"DEV01"})
            self.assertEqual(ab["summary_repetitions"]["DEV01"]["A"]["task_success"]["n"], 3)

            # Scores CSV writes and reloads cleanly without NaN
            scores_out = Path(tmp) / "scores.csv"
            ev.write_scores_csv(scores_out, ab["score_rows"])
            reloaded = ev.read_scores_csv(scores_out)
            self.assertEqual(len(reloaded), len(ab["score_rows"]))
            self.assertNotIn("NaN", scores_out.read_text(encoding="utf-8"))
            json.dumps(ab["summary_primary"], allow_nan=False)
            json.dumps(ab["summary_repetitions"], allow_nan=False)


if __name__ == "__main__":
    unittest.main()
