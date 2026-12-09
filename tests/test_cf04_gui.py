"""CF-04: GUI mapping, launcher diagnostics, headless rendering and export."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import gui
from src.local_explore import explore
from src.request_adapter import RequestValidationError

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "documents.csv"


class FormMappingTests(unittest.TestCase):
    def form(self, **overrides):
        base = {
            "query": "Quiero investigar IA aplicada al tráfico",
            "career": "Ingeniería de Sistemas",
            "months": "4",
            "budget": "0",
            "data_access": "Solo fuentes públicas",
            "data_detail": "Dataset aún no identificado",
            "skills": "Python, pandas",
            "hardware": "Laptop sin GPU",
            "constraints": ["Solo datos públicos"],
        }
        base.update(overrides)
        return base

    def test_exact_values_and_zero_budget(self):
        request = gui.collect_request(self.form())
        self.assertEqual((request["months"], request["budget"]), (4, 0))
        self.assertEqual(request["skills"], ["Python", "pandas"])
        self.assertEqual(request["career"], "Ingeniería de Sistemas")
        self.assertEqual(request["data_access"], "Solo fuentes públicas")
        self.assertIn("Dataset aún no identificado", request["data_constraints"])
        self.assertEqual(request["query"], "Quiero investigar IA aplicada al tráfico")

    def test_unknown_selectors_become_null(self):
        request = gui.collect_request(self.form(career="Sin definir", data_access="Por determinar",
                                                months="", budget="", skills="", data_detail="",
                                                constraints=[]))
        self.assertIsNone(request["career"])
        self.assertIsNone(request["data_access"])
        self.assertIsNone(request["months"])
        self.assertIsNone(request["budget"])
        self.assertEqual(request["skills"], [])
        self.assertEqual(request["data_constraints"], [])

    def test_all_context_fields_can_be_empty(self):
        request = gui.collect_request({
            "query": "Quiero investigar algo de analítica de datos",
            "career": "", "months": "", "budget": "", "data_access": "", "data_detail": "",
            "skills": "", "hardware": "", "constraints": [],
        })
        self.assertEqual(request["query"], "Quiero investigar algo de analítica de datos")
        self.assertIsNone(request["career"])
        self.assertIsNone(request["months"])
        self.assertIsNone(request["budget"])
        self.assertIsNone(request["data_access"])
        self.assertIsNone(request["hardware"])
        self.assertEqual(request["skills"], [])
        self.assertEqual(request["data_constraints"], [])

    def test_invalid_values_are_rejected_before_execution(self):
        for override in ({"months": "0"}, {"months": "cuatro"}, {"budget": "-1"}, {"query": "   "}):
            with self.subTest(override=override), self.assertRaises(RequestValidationError):
                gui.collect_request(self.form(**override))


class LauncherTests(unittest.TestCase):
    def test_python_executable_and_diagnostic(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertIsNone(gui.python_executable(root))
            self.assertIn(".venv", gui.launcher_diagnostic(root))
            target = root / ".venv" / "Scripts"
            target.mkdir(parents=True)
            (target / "python.exe").write_text("x", encoding="utf-8")
            self.assertEqual(gui.python_executable(root), target / "python.exe")
            self.assertEqual(gui.launcher_diagnostic(root), "")

    def test_launcher_file_uses_its_own_directory(self):
        content = (ROOT / "Iniciar_ThesisAgent.bat").read_text(encoding="utf-8")
        self.assertIn('cd /d "%~dp0"', content)
        self.assertIn("--gui", content)
        self.assertNotIn("LLM_API_KEY", content)

    def test_launch_reports_missing_tk_without_opening_a_window(self):
        import tkinter as tk

        with patch("tkinter.Tk", side_effect=tk.TclError("no display")):
            self.assertEqual(gui.launch(), 2)

    def test_cli_gui_flag_opens_the_window_entry_point(self):
        import main as cli

        with patch("src.gui.launch", return_value=0) as launch:
            self.assertEqual(cli.run_cli(["--gui"]), 0)
        launch.assert_called_once_with()


class SessionFlowTests(unittest.TestCase):
    def values(self, **overrides):
        base = {"free_tier_confirmed": True, "consent_accepted": True}
        base.update(overrides)
        return base

    def test_only_two_confirmations_are_needed(self):
        session = gui.build_session(self.values())
        self.assertTrue(session.free_tier_confirmed)
        self.assertTrue(session.consent_accepted)
        self.assertFalse(hasattr(session, "rpm"))

    def test_missing_confirmations_are_rejected(self):
        from src.operation import OperationError

        for name, override in {
            "free tier": {"free_tier_confirmed": False},
            "consent": {"consent_accepted": False},
        }.items():
            with self.subTest(name=name), self.assertRaises(OperationError):
                gui.build_session(self.values(**override))

    def test_admission_allows_consecutive_investigations_and_blocks_on_local_exhaustion(self):
        from datetime import datetime, timezone
        from src.operation import Ledger, evaluate_admission

        now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
        session = gui.build_session(self.values(), now=now)
        with tempfile.TemporaryDirectory() as td:
            ledger = Ledger(Path(td) / "ledger.json")
            first = evaluate_admission(session, ledger, now)
            self.assertTrue(first.allowed)
            self.assertEqual(first.attempt_budget, 18)
            for index in range(9):
                ledger.reserve(
                    run_id=f"R{index}", attempt_index=1, phase="provider_request",
                    model="gemini-3.1-flash-lite", payload_bytes=10, now=now,
                )
            second = evaluate_admission(session, ledger, now)
            self.assertTrue(second.allowed)
            self.assertEqual(second.attempt_budget, 18)
            for index in range(9, 34):
                ledger.reserve(
                    run_id=f"R{index}", attempt_index=1, phase="provider_request",
                    model="gemini-3.1-flash-lite", payload_bytes=10, now=now,
                )
            blocked = evaluate_admission(session, ledger, now)
            self.assertFalse(blocked.allowed)
            self.assertEqual(blocked.reason, "local_budget_exhausted")

    def test_session_store_persists_config_and_optional_protected_key(self):
        from src import session_store

        canary = "CANARY_SYNTHETIC_GUI_123456"
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "session.json"
            session = gui.build_session(self.values())
            config = {
                "model": session.model,
                "free_tier_confirmed": True,
                "consent_accepted": True,
                "confirmed_at": session.confirmed_at.isoformat(),
            }
            session_store.save(config, key=canary, remember_key=True, path=path)
            stored_text = path.read_text(encoding="utf-8")
            self.assertNotIn(canary, stored_text)
            loaded, key, error = session_store.load(path)
            self.assertEqual(loaded["model"], session.model)
            self.assertIsNone(error)
            if session_store.secure_store_available():
                self.assertEqual(key, canary)
            else:
                self.assertIsNone(key)
            session_store.clear_key(path)
            _loaded, key_after, _error = session_store.load(path)
            self.assertIsNone(key_after)
            session_store.delete(path)
            self.assertFalse(path.exists())

    def test_store_without_remember_never_writes_the_key(self):
        from src import session_store

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "session.json"
            session = gui.build_session(self.values())
            session_store.save(
                {"model": session.model, "free_tier_confirmed": True,
                 "consent_accepted": True, "confirmed_at": session.confirmed_at.isoformat()},
                key="CANARY_NOT_STORED",
                remember_key=False,
                path=path,
            )
            self.assertNotIn("CANARY_NOT_STORED", path.read_text(encoding="utf-8"))
            _loaded, key, _error = session_store.load(path)
            self.assertIsNone(key)

    def test_session_never_contains_the_synthetic_key(self):
        from dataclasses import asdict

        canary = "CANARY_SYNTHETIC_GUI_123456"
        session = gui.build_session(self.values())
        self.assertNotIn(canary, json.dumps(asdict(session), default=str))
        self.assertNotIn("key", asdict(session))


class ExportTests(unittest.TestCase):
    def test_markdown_export_is_utf8_and_atomic(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "informe.md"
            gui.write_markdown(target, "# Informe\n\n- Consulta: análisis de datos\n")
            self.assertIn("análisis", target.read_text(encoding="utf-8"))

    def test_write_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(OSError):
                gui.write_markdown(Path(td), "contenido")


def _needs_clarification():
    return {
        "status": "NEEDS_CLARIFICATION",
        "close_reason": "needs_clarification",
        "task": {
            "research_interest": "traffic",
            "scope": "unknown",
            "unknowns": ["dataset"],
            "clarification_questions": ["¿Qué distrito deseas analizar?"],
            "constraints": {"months": 4},
        },
        "evidence": {"documents": [{"document_id": "D0001", "title": "Doc", "year": 2024,
                                    "score": 0.5, "url": "https://example.org/D0001"}],
                     "statistics": {"corpus": {"document_count": 1}, "topic": {"matched_count": 1}}},
        "draft": {"alternatives": [], "selected": None},
        "validation": None,
        "session": None,
        "metrics": {"llm_calls": 1, "max_calls": 18, "sessions": 0, "tokens_reported": 20,
                    "usage_report": "complete"},
        "limitations": ["Falta definir el alcance."],
        "attempts": [],
    }


def _success_with_selected():
    return {
        "status": "SUCCESS",
        "close_reason": "completed",
        "task": {"research_interest": "x", "scope": "y", "unknowns": [], "clarification_questions": [],
                 "constraints": {"months": 4}},
        "evidence": {"documents": [{"document_id": "D0001", "title": "Doc", "year": 2024,
                                    "score": 0.9, "url": "https://example.org/D0001"}],
                     "statistics": {"corpus": {"document_count": 1}, "topic": {"matched_count": 1}},
                     "research_lines": [{"line_id": "L0123456789ab", "name": "Ingeniería de software"}]},
        "draft": {"selected": {"title": "T", "question": "Q", "objective": "O", "methodology": "M",
                               "data_requirements": "D", "evaluation_metrics": ["F1"], "plan": [],
                               "reference_ids": ["D0001"], "limitations": []}},
        "validation": {"status": "PASS", "findings": []},
        "report": "# Informe\n\n- Estado: SUCCESS",
        "metrics": {"llm_calls": 9, "max_calls": 18, "sessions": 1},
        "limitations": [],
        "attempts": [{"attempt_index": 1, "phase": "provider_request", "http_status": 200,
                      "error_type": None, "payload_bytes": 120}],
    }


class WidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk

        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as error:
            raise unittest.SkipTest(f"Tk unavailable: {error}")
        cls.root = root

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def make_app(self):
        with tempfile.TemporaryDirectory() as td:
            app = gui.App(self.root, results_root=td)
        return app

    def test_needs_clarification_renders_real_questions(self):
        app = self.make_app()
        app._render(_needs_clarification())
        self.assertIn("Necesitamos más información", app.result_banner.cget("text"))
        body = app.task_text.get("1.0", "end")
        self.assertIn("¿Qué distrito deseas analizar?", body)
        self.assertTrue(app.retry_button.instate(["!disabled"]))

    def test_success_renders_proposal_and_references(self):
        app = self.make_app()
        app._render(_success_with_selected())
        self.assertIn("Propuesta preliminar lista", app.result_banner.cget("text"))
        self.assertIn("Pregunta: Q", app.proposal_text.get("1.0", "end"))
        rows = app.evidence_tree.get_children()
        self.assertEqual(len(rows), 1)
        self.assertIn("D0001", app.evidence_tree.item(rows[0], "values")[0])
        self.assertIn("score ordena", app.evidence_stats.cget("text"))
        self.assertIn("Estado: SUCCESS", app.report_text.get("1.0", "end"))
        self.assertTrue(app.retry_button.instate(["disabled"]))

    def test_local_result_is_labeled_and_not_a_proposal(self):
        app = self.make_app()
        result = explore("aprendizaje")
        result["request_id"] = result["run_id"] = "GUI_LOCAL"
        app._render(result)
        self.assertIn("Antecedentes documentales", app.result_banner.cget("text"))
        self.assertIn("Solo recuperación documental", app.result_detail.cget("text"))
        self.assertIn("No se generó una propuesta completa", app.proposal_text.get("1.0", "end"))
        self.assertTrue(app.evidence_tree.get_children())

    def test_failed_and_partial_states_do_not_fake_success(self):
        app = self.make_app()
        app._render({"status": "FAILED", "close_reason": "provider_error", "task": None,
                     "evidence": None, "draft": None, "validation": None, "report": None,
                     "metrics": {"llm_calls": 1, "max_calls": 18, "sessions": 0},
                     "limitations": ["Error real del proveedor."], "attempts": []})
        self.assertIn("No se pudo completar", app.result_banner.cget("text"))
        self.assertIn("No se pudo interpretar tu idea", app.task_text.get("1.0", "end"))
        self.assertIn("La validación no se ejecutó", app.validation_text.get("1.0", "end"))
        self.assertIn("No se generó una propuesta completa", app.proposal_text.get("1.0", "end"))

    def test_apply_session_accepts_confirmations_and_keeps_key_in_memory_only(self):
        from dataclasses import asdict

        app = self.make_app()
        canary = "CANARY_SYNTHETIC_GUI_ABC"
        app._apply_session(
            {"free_tier_confirmed": True, "consent_accepted": True},
            canary,
        )
        self.assertTrue(app.session.free_tier_confirmed)
        self.assertEqual(app._api_key, canary)
        self.assertNotIn(canary, json.dumps(asdict(app.session), default=str))
        from src.operation import OperationError

        with self.assertRaises(OperationError):
            app._apply_session({"free_tier_confirmed": False, "consent_accepted": True}, canary)
        self.assertTrue(app.session.free_tier_confirmed)

    def test_reset_clears_previous_result_and_error(self):
        app = self.make_app()
        app._result = _success_with_selected()
        app._render(_success_with_selected())
        app._reset_result_view("Preparando la consulta…")
        self.assertIsNone(app._result)
        self.assertIn("Preparando la consulta", app.activity_text.get("1.0", "end"))
        self.assertEqual(app.summary_text.get("1.0", "end").strip(), "")
        self.assertTrue(app.export_button.instate(["disabled"]))

    def test_activity_events_are_shown_with_friendly_stage_labels(self):
        app = self.make_app()
        app._append_activity({"stage": "evidence_retrieval", "summary": "Retrieved 5 document(s)", "status": "completed"})
        self.assertIn("Buscando antecedentes", app.activity_text.get("1.0", "end"))
        self.assertIn("Buscando antecedentes", app.result_detail.cget("text"))

    def test_export_content_uses_the_current_execution_only(self):
        app = self.make_app()
        self.assertEqual(app.export_content(), (None, "informe.md"))
        app._result = _success_with_selected()
        content, name = app.export_content()
        self.assertEqual(name, "informe.md")
        self.assertIn("Estado: SUCCESS", content)

    def test_saved_session_is_loaded_on_start(self):
        from src import session_store

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "session.json"
            session = gui.build_session({"free_tier_confirmed": True, "consent_accepted": True})
            session_store.save(
                {"model": session.model, "free_tier_confirmed": True,
                 "consent_accepted": True, "confirmed_at": session.confirmed_at.isoformat()},
                key="CANARY_RESTART",
                remember_key=True,
                path=path,
            )
            import tkinter as tk

            root = tk.Tk()
            root.withdraw()
            app = gui.App(root, results_root=Path(td) / "runs", session_path=path)
            self.assertIsNotNone(app.session)
            if session_store.secure_store_available():
                self.assertEqual(app._api_key, "CANARY_RESTART")
            root.destroy()

    def test_running_state_blocks_a_second_execution(self):
        app = self.make_app()
        app._set_running(True)
        started = []

        def job():
            started.append(1)
            return {}

        app._start_worker(job)
        self.assertEqual(started, [])
        self.assertTrue(app.local_button.instate(["disabled"]))

    def test_chart_and_coverage_use_current_run_data(self):
        app = self.make_app()
        app._render(_success_with_selected())
        self.assertEqual(len(app.chart._documents), 1)
        self.assertAlmostEqual(app.chart._documents[0]["score"], 0.9)
        self.assertEqual((app.coverage._matched, app.coverage._total), (1, 1))

    def test_failure_resets_metrics_and_disables_actions(self):
        app = self.make_app()
        app._render(_success_with_selected())
        app._render_failure("AdmissionError", "local_budget_exhausted")
        self.assertEqual(app.metric_values["attempts"].cget("text"), "—")
        self.assertTrue(app.retry_button.instate(["disabled"]))
        self.assertTrue(app.export_button.instate(["disabled"]))
        self.assertIn("límite local", app.result_detail.cget("text"))

    def test_new_investigation_clears_workspace(self):
        app = self.make_app()
        app._render(_success_with_selected())
        app._new_investigation()
        self.assertIsNone(app._result)
        self.assertEqual(app.result_banner.cget("text"), "Tu espacio de trabajo")
        self.assertTrue(app.export_button.instate(["disabled"]))

    def test_design_system_defines_primary_style(self):
        app = self.make_app()
        self.assertTrue(app.style.lookup("Primary.TButton", "background"))
        self.assertTrue(app.style.lookup("TNotebook.Tab", "padding"))

    def test_real_g2_run_renders_proposal_focused_summary(self):
        import json

        data = json.loads(
            (ROOT / "tests" / "fixtures" / "g2_run_v17" / "run.json").read_text(encoding="utf-8")
        )
        app = self.make_app()
        app._render(data)
        self.assertIn("Predicción de deserción", app.summary_proposal_title.cget("text"))
        self.assertIn("Requiere ajustes", app.summary_viability.cget("text"))
        self.assertIn("Los datos públicos", app.risks_text.get("1.0", "end"))
        self.assertIn("Acción:", app.risks_text.get("1.0", "end"))
        self.assertIn("0 con resumen inspeccionable", app.evidence_summary.cget("text"))
        self.assertTrue(app.retry_button.instate(["!disabled"]))

    def test_real_g2_run_plan_references_and_alternatives(self):
        import json

        data = json.loads(
            (ROOT / "tests" / "fixtures" / "g2_run_v17" / "run.json").read_text(encoding="utf-8")
        )
        app = self.make_app()
        app._render(data)
        plan_rows = app.plan_tree.get_children()
        self.assertEqual(len(plan_rows), 4)
        self.assertIn("Recolección", app.plan_tree.item(plan_rows[0], "values")[0])
        ref_rows = app.references_tree.get_children()
        self.assertEqual(len(ref_rows), 2)
        self.assertEqual(app.references_tree.item(ref_rows[0], "values")[5], "no")
        self.assertEqual(len(app.alternatives_holder.winfo_children()), 2)
        self.assertIn("Pregunta:", app.proposal_text.get("1.0", "end"))

    def test_real_g2_run_validation_is_spanish_and_markdown_is_rendered(self):
        import json

        data = json.loads(
            (ROOT / "tests" / "fixtures" / "g2_run_v17" / "run.json").read_text(encoding="utf-8")
        )
        app = self.make_app()
        app._render(data)
        body = app.validation_text.get("1.0", "end")
        self.assertIn("Los datos públicos", body)
        self.assertIn("Auditoría semántica generativa", body)
        report = app.report_text.get("1.0", "end")
        self.assertIn("Cronograma", report)
        self.assertNotIn("###", report)
        self.assertNotIn("| Actividad |", report)

    def test_evidence_scores_are_visually_shorter_but_not_rounded_in_json(self):
        import json

        data = json.loads(
            (ROOT / "tests" / "fixtures" / "g2_run_v17" / "run.json").read_text(encoding="utf-8")
        )
        app = self.make_app()
        app._render(data)
        row = app.evidence_tree.get_children()[0]
        shown = app.evidence_tree.item(row, "values")[3]
        self.assertEqual(shown, "0.285")
        raw = data["evidence"]["documents"][0]["score"]
        self.assertNotEqual(str(raw), shown)

    def test_v18_reference_table_separates_line_ids(self):
        import json

        data = json.loads(
            (ROOT / "tests" / "fixtures" / "g2_run_v18" / "run.json").read_text(encoding="utf-8")
        )
        app = self.make_app()
        app._render(data)
        rows = app.references_tree.get_children()
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(
            str(app.references_tree.item(row, "values")[0]).startswith("D") for row in rows
        ))
        self.assertIn("L8e892736c917", app.research_line_refs.cget("text"))

    def test_v18_pending_semantic_findings_are_visible(self):
        import json

        from src.pipeline import _semantic_pending_findings

        data = json.loads(
            (ROOT / "tests" / "fixtures" / "g2_run_v18" / "run.json").read_text(encoding="utf-8")
        )
        pending = _semantic_pending_findings(data["validation_initial"], data["validation_final"])
        data["validation"]["findings"] = list(data["validation"]["findings"]) + pending
        app = self.make_app()
        app._render(data)
        self.assertIn("Pendiente", app.validation_text.get("1.0", "end"))
        self.assertIn("Pendiente de verificación", app.risks_text.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
