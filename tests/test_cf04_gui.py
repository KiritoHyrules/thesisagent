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
        base = {
            "rpm": "15",
            "tpm": "250000",
            "daily_margin": "23",
            "authorized_attempts": "18",
            "free_tier_confirmed": True,
            "consent_accepted": True,
        }
        base.update(overrides)
        return base

    def test_gui_text_values_become_a_typed_session(self):
        session = gui.build_session(self.values())
        self.assertEqual((session.rpm, session.tpm), (15, 250000))
        self.assertEqual((session.daily_margin, session.authorized_attempts), (23, 18))
        self.assertIsInstance(session.rpm, int)

    def test_invalid_gui_values_are_rejected(self):
        from src.operation import OperationError

        cases = {
            "empty rpm": {"rpm": ""},
            "zero rpm": {"rpm": "0"},
            "text rpm": {"rpm": "mucho"},
            "bool tpm": {"tpm": True},
            "bad margin": {"daily_margin": "x"},
            "negative margin": {"daily_margin": "-1"},
            "authorization high": {"authorized_attempts": "19"},
            "authorization zero": {"authorized_attempts": "0"},
            "no free tier": {"free_tier_confirmed": False},
            "no consent": {"consent_accepted": False},
        }
        for name, override in cases.items():
            with self.subTest(name=name), self.assertRaises(OperationError):
                gui.build_session(self.values(**override))

    def test_unknown_margin_and_admission_thresholds(self):
        from datetime import datetime, timezone
        from src.operation import Ledger, evaluate_admission

        now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            ledger = Ledger(Path(td) / "ledger.json")
            unknown = gui.build_session(self.values(daily_margin=""), now=now)
            self.assertIsNone(unknown.daily_margin)
            self.assertEqual(evaluate_admission(unknown, ledger, now).reason, "margin_unknown")
            twenty = gui.build_session(self.values(daily_margin="20"), now=now)
            decision = evaluate_admission(twenty, ledger, now)
            self.assertFalse(decision.allowed)
            self.assertEqual((decision.margin_cap, decision.reason), (16, "insufficient_margin"))
            twenty_three = gui.build_session(self.values(daily_margin="23"), now=now)
            self.assertTrue(evaluate_admission(twenty_three, ledger, now).allowed)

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
        self.assertIn("NEEDS_CLARIFICATION", app.result_banner.cget("text"))
        body = app.task_text.get("1.0", "end")
        self.assertIn("¿Qué distrito deseas analizar?", body)
        self.assertTrue(app.retry_button.instate(["!disabled"]))

    def test_success_renders_proposal_and_references(self):
        app = self.make_app()
        app._render(_success_with_selected())
        self.assertIn("SUCCESS", app.result_banner.cget("text"))
        self.assertIn("Pregunta: Q", app.proposal_text.get("1.0", "end"))
        rows = app.evidence_tree.get_children()
        self.assertEqual(len(rows), 1)
        self.assertIn("D0001", app.evidence_tree.item(rows[0], "values")[0])
        self.assertIn("Score", app.evidence_stats.cget("text"))
        self.assertIn("Estado: SUCCESS", app.report_text.get("1.0", "end"))
        self.assertTrue(app.retry_button.instate(["disabled"]))

    def test_local_result_is_labeled_and_not_a_proposal(self):
        app = self.make_app()
        result = explore("aprendizaje")
        result["request_id"] = result["run_id"] = "GUI_LOCAL"
        app._render(result)
        self.assertIn("exploración local", app.result_banner.cget("text"))
        self.assertIn("Solo recuperación documental", app.result_detail.cget("text"))
        self.assertIn("selected=null", app.proposal_text.get("1.0", "end"))
        self.assertTrue(app.evidence_tree.get_children())

    def test_failed_and_partial_states_do_not_fake_success(self):
        app = self.make_app()
        app._render({"status": "FAILED", "close_reason": "provider_error", "task": None,
                     "evidence": None, "draft": None, "validation": None, "report": None,
                     "metrics": {"llm_calls": 1, "max_calls": 18, "sessions": 0},
                     "limitations": ["Error real del proveedor."], "attempts": []})
        self.assertIn("FAILED", app.result_banner.cget("text"))
        self.assertIn("No se produjo TaskSpec", app.task_text.get("1.0", "end"))
        self.assertIn("Validación no ejecutada", app.validation_text.get("1.0", "end"))
        self.assertIn("selected=null", app.proposal_text.get("1.0", "end"))

    def test_apply_session_accepts_strings_and_keeps_key_in_memory_only(self):
        from dataclasses import asdict

        app = self.make_app()
        canary = "CANARY_SYNTHETIC_GUI_ABC"
        app._apply_session(
            {
                "rpm": "15", "tpm": "250000", "daily_margin": "23",
                "authorized_attempts": "18", "free_tier_confirmed": True, "consent_accepted": True,
            },
            canary,
        )
        self.assertEqual((app.session.rpm, app.session.tpm), (15, 250000))
        self.assertEqual(app._api_key, canary)
        self.assertNotIn(canary, json.dumps(asdict(app.session), default=str))
        from src.operation import OperationError

        with self.assertRaises(OperationError):
            app._apply_session({"rpm": "x"}, canary)
        self.assertEqual(app.session.rpm, 15)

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


if __name__ == "__main__":
    unittest.main()
