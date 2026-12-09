"""Launch the real Tk app, drive its states and capture screenshots.

This is a verification harness, not part of the product runtime. It uses a
declared local fixture for the "full result" screen (never presented as a real
generative run) and the real deterministic local engine for antecedents.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tkinter as tk

from src import gui, session_store
from src.local_explore import explore

gui._enable_dpi_awareness()

OUT = ROOT / "results" / "qa" / "ui"


def _success_fixture() -> dict:
    return {
        "status": "SUCCESS",
        "close_reason": "completed",
        "mode": "pipeline",
        "label": "Fixture local de demostración (no es una corrida generativa real)",
        "task": {
            "research_interest": "Detección temprana de deserción estudiantil",
            "scope": "Una facultad de ingeniería, datos públicos agregados",
            "unknowns": [],
            "clarification_questions": [],
            "constraints": {"months": 4, "budget": 0, "data_access": "Solo fuentes públicas"},
        },
        "evidence": {
            "documents": [
                {"document_id": "D0001", "title": "Predicción de deserción con aprendizaje automático",
                 "year": 2024, "score": 0.82, "url": "https://example.org/D0001"},
                {"document_id": "D0002", "title": "Analítica académica y retención universitaria",
                 "year": 2023, "score": 0.74, "url": "https://example.org/D0002"},
                {"document_id": "D0003", "title": "Indicadores tempranos de riesgo estudiantil",
                 "year": 2022, "score": 0.61, "url": "https://example.org/D0003"},
                {"document_id": "D0004", "title": "Modelos explicables para políticas educativas",
                 "year": 2024, "score": 0.48, "url": "https://example.org/D0004"},
                {"document_id": "D0005", "title": "Ética y sesgos en analítica educativa",
                 "year": 2021, "score": 0.31, "url": "https://example.org/D0005"},
            ],
            "statistics": {"corpus": {"document_count": 119}, "topic": {"matched_count": 37}},
            "research_lines": [{"line_id": "L01", "name": "Ingeniería de software"},
                               {"line_id": "L02", "name": "Ciencia de datos aplicada"}],
        },
        "draft": {"selected": {
            "title": "Modelo explicable para detectar riesgo de deserción en una facultad de ingeniería",
            "question": "¿Qué indicadores tempranos permiten identificar estudiantes en riesgo con datos agregados?",
            "objective": "Construir y evaluar un modelo explicable de riesgo con datos públicos.",
            "methodology": "CRISP-ML(Q): preparación, modelado supervisado y evaluación con validación cruzada.",
            "data_requirements": "Registros académicos agregados y anonimizados; sin datos personales.",
            "evaluation_metrics": ["F1", "AUC-ROC", "Exactitud balanceada"],
            "plan": ["Semanas 1-2: revisión", "Semanas 3-6: datos", "Semanas 7-10: modelo", "Semanas 11-12: informe"],
            "reference_ids": ["D0001", "D0002", "D0003"],
            "limitations": ["Datos agregados reducen el detalle por estudiante."],
        }},
        "validation": {"status": "PASS", "findings": [
            {"severity": "INFO", "field": "selected.methodology", "message": "Metodología coherente con el objetivo."},
        ]},
        "report": "# Informe preliminar\n\n- Estado: SUCCESS\n- Evidencia: 5 documentos del corpus.\n",
        "metrics": {"llm_calls": 9, "max_calls": 18, "sessions": 1, "tokens_reported": 28410,
                    "usage_report": "complete"},
        "limitations": ["No es una revisión sistemática.", "Requiere revisión académica humana."],
        "attempts": [{"attempt_index": 1, "phase": "provider_request", "http_status": 200,
                      "error_type": None, "payload_bytes": 640}],
        "storage": {"ok": True, "run_dir": "results/runs/demo-fixture", "errors": []},
    }


def _clarification_fixture() -> dict:
    return {
        "status": "NEEDS_CLARIFICATION", "close_reason": "needs_clarification",
        "task": {"research_interest": "tráfico", "scope": "desconocido",
                 "unknowns": ["ciudad", "dataset"],
                 "clarification_questions": ["¿Qué distrito deseas analizar?",
                                            "¿Tienes acceso a datos de tráfico?"],
                 "constraints": {"months": 4}},
        "evidence": {"documents": [{"document_id": "D0001", "title": "Movilidad urbana",
                                    "year": 2024, "score": 0.5,
                                    "url": "https://example.org/D0001"}],
                     "statistics": {"corpus": {"document_count": 119}, "topic": {"matched_count": 12}}},
        "draft": {"selected": None}, "validation": None,
        "metrics": {"llm_calls": 1, "max_calls": 18, "sessions": 0, "tokens_reported": 20,
                    "usage_report": "complete"},
        "limitations": ["Falta definir el alcance."], "attempts": [],
    }


def _failed_fixture() -> dict:
    return {"status": "FAILED", "close_reason": "provider_error", "task": None,
            "evidence": None, "draft": None, "validation": None, "report": None,
            "metrics": {"llm_calls": 1, "max_calls": 18, "sessions": 0},
            "limitations": ["Error real del proveedor."], "attempts": []}


def _grab(widget, path: Path) -> bool:
    """Capture a Tk window via Win32 PrintWindow (works even if occluded)."""
    import ctypes
    from ctypes import wintypes

    from PIL import Image

    widget.update_idletasks()
    widget.update()
    if not widget.winfo_ismapped():
        return False
    frame = widget.wm_frame()
    hwnd = int(frame, 16) if frame else widget.winfo_id()
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 20 or height < 20:
        return False
    hdc = user32.GetWindowDC(hwnd)
    memdc = gdi32.CreateCompatibleDC(hdc)
    bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
    previous = gdi32.SelectObject(memdc, bitmap)
    try:
        if not user32.PrintWindow(hwnd, memdc, 2):  # PW_RENDERFULLCONTENT
            return False

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD),
            ]

        class BITMAPINFO(ctypes.Structure):
            _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = width
        info.bmiHeader.biHeight = -height
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0
        buffer = ctypes.create_string_buffer(width * height * 4)
        if not gdi32.GetDIBits(memdc, bitmap, 0, height, buffer, ctypes.byref(info), 0):
            return False
        image = Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1).convert("RGB")
        offset_x = widget.winfo_rootx() - rect.left
        offset_y = widget.winfo_rooty() - rect.top
        client_w, client_h = widget.winfo_width(), widget.winfo_height()
        image = image.crop((offset_x, offset_y, offset_x + client_w, offset_y + client_h))
        image.save(path)
        return True
    finally:
        gdi32.SelectObject(memdc, previous)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memdc)
        user32.ReleaseDC(hwnd, hdc)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    tmp = tempfile.TemporaryDirectory()
    app = gui.App(root, results_root=Path(tmp.name) / "runs")
    root.lift()
    shots = []

    def shot(name: str) -> None:
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        root.lift()
        root.focus_force()
        root.update()
        path = OUT / f"{name}.png"
        if _grab(root, path):
            shots.append(str(path.relative_to(ROOT)))

    shot("01_inicio")

    app._reset_result_view("Preparando la consulta…")
    app._set_running(True)
    app._show_state("processing")
    shot("01b_procesamiento")
    app._set_running(False)

    app._config_window()
    for child in root.winfo_children():
        if isinstance(child, tk.Toplevel):
            try:
                root.attributes("-topmost", False)
            except tk.TclError:
                pass
            child.geometry("620x660+120+60")
            child.lift()
            child.focus_force()
            try:
                child.attributes("-alpha", 1.0)
                child.attributes("-topmost", True)
            except tk.TclError:
                pass
            child.wait_visibility()
            child.update_idletasks()
            child.update()
            dialog = OUT / "02_configuracion.png"
            if _grab(child, dialog):
                shots.append(str(dialog.relative_to(ROOT)))
            child.destroy()
            try:
                root.attributes("-topmost", True)
                root.lift()
            except tk.TclError:
                pass
            break
    root.update()

    local = explore("aprendizaje")
    local["request_id"] = local["run_id"] = "GUI_LOCAL"
    app._activity_events = []
    app._render(local)
    app._show_state("results")
    shot("03_antecedentes_local")
    app.result_notebook.select(2)
    shot("04_antecedentes_grafico")

    app._activity_events = []
    app._render(_success_fixture())
    app._show_state("results")
    app.result_notebook.select(0)
    shot("05_resultado_completo")
    app.result_notebook.select(1)
    shot("06_propuesta")
    app.result_notebook.select(3)
    shot("07_validacion")
    app.result_notebook.select(6)
    shot("08_actividad")

    # real offline pipeline (no client, no network) to show authentic trace events
    from src.pipeline import run_pipeline

    events: list[dict] = []
    real = run_pipeline(
        {"request_id": "UI_REAL_EVENTS", "query": "aprendizaje"},
        config={"client": None, "results_dir": None, "trace_observer": events.append},
    )
    app._activity_events = list(events)
    app._render(real)
    app._show_state("results")
    app.result_notebook.select(6)
    shot("08b_actividad_real")

    # real G2 v1.7 run as a labeled presentation fixture, with v1.8 normalization in memory
    import json

    from src.constraints import apply_constraints
    from src.pipeline import _generate_report, _semantic_pending_findings, _status_from_findings
    from src.validation import validate_proposal
    from src.validation import merge_llm_review, validate_proposal

    real = json.loads((ROOT / "tests" / "fixtures" / "g2_run_v17" / "run.json").read_text(encoding="utf-8"))
    real_query = ((real.get("evidence") or {}).get("statistics") or {}).get("topic", {}).get("query", "")
    real["task"] = apply_constraints(dict(real.get("task") or {}), {"query": real_query})
    real_evidence = dict(real.get("evidence") or {})
    from src.data_engine import DataEngine

    corpus_engine = DataEngine(str(ROOT / "data" / "documents.csv"))
    real_docs = []
    for doc in (real_evidence.get("documents") or []):
        if not isinstance(doc, dict):
            continue
        record = corpus_engine.get_document(doc.get("document_id")) or {}
        real_docs.append({
            **doc,
            "authors": record.get("authors") or None,
            "document_type": record.get("document_type") or None,
            "source": record.get("source") or None,
            "topic": record.get("topic") or None,
            "abstract_available": bool((record.get("abstract") or "").strip()),
        })
    real_with_abstract = sum(1 for doc in real_docs if doc.get("abstract_available") is True)
    real_stats = dict(real_evidence.get("statistics") or {})
    real_stats["content"] = {
        "documents": len(real_docs),
        "with_abstract": real_with_abstract,
        "without_abstract": len(real_docs) - real_with_abstract,
        "content_coverage": (real_with_abstract / len(real_docs)) if real_docs else 0.0,
    }
    real_evidence["documents"] = real_docs
    real_evidence["statistics"] = real_stats
    real["evidence"] = real_evidence
    deterministic = validate_proposal(real.get("draft") or {}, real["task"], real_evidence, [])
    real["validation"] = merge_llm_review(
        deterministic, {"findings": (real.get("validation") or {}).get("findings") or []}
    )
    real["report"] = _generate_report(real)
    real["label"] = (
        "Fixture de presentación: run real G2 v1.7 (PARTIAL/REVISE). "
        "La normalización de restricciones y la validación v1.8 se aplicaron solo para esta captura; "
        "el run original no se modificó."
    )
    trace_file = ROOT / "tests" / "fixtures" / "g2_run_v17" / f"trace_{real['run_id']}.jsonl"
    app._activity_events = [
        json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    app._render(real)
    app._show_state("results")
    app.result_notebook.select(0)
    shot("13_g2_real_resumen")
    app.result_notebook.select(1)
    shot("14_g2_real_propuesta")
    app.result_notebook.select(2)
    shot("15_g2_real_evidencia")
    app.result_notebook.select(3)
    shot("16_g2_real_validacion")
    app.result_notebook.select(5)
    shot("17_g2_real_informe")
    app.result_notebook.select(6)
    shot("18_g2_real_actividad")

    # real G2 v1.8 run (S2 call_limit): pending semantic findings + typed line IDs
    v18 = json.loads((ROOT / "tests" / "fixtures" / "g2_run_v18" / "run.json").read_text(encoding="utf-8"))
    v18_det = validate_proposal(v18.get("draft") or {}, v18.get("task") or {}, v18.get("evidence") or {}, [])
    v18_pending = _semantic_pending_findings(v18["validation_initial"], v18_det)
    v18["validation"] = {
        **v18_det,
        "findings": list(v18_det.get("findings") or []) + v18_pending,
        "status": _status_from_findings(
            list(v18_det.get("findings") or []) + v18_pending, v18_det.get("checks") or {}
        ),
    }
    v18["report"] = _generate_report(v18)
    v18["label"] = (
        "Fixture de presentación: run real G2 v1.8 (PARTIAL/REVISE, S2 call_limit). "
        "Los hallazgos semánticos iniciales se muestran como pendientes; el run original no se modificó."
    )
    v18_trace = ROOT / "tests" / "fixtures" / "g2_run_v18" / f"trace_{v18['run_id']}.jsonl"
    app._activity_events = [
        json.loads(line) for line in v18_trace.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    app._render(v18)
    app._show_state("results")
    app.result_notebook.select(0)
    shot("19_g2_v18_resumen")
    app.result_notebook.select(1)
    shot("20_g2_v18_propuesta")
    app.result_notebook.select(2)
    shot("21_g2_v18_evidencia")
    app.result_notebook.select(3)
    shot("22_g2_v18_validacion")
    app.validation_text.see("end")
    shot("22b_g2_v18_pendientes")
    app.result_notebook.select(5)
    shot("23_g2_v18_informe")

    app._activity_events = []
    app._render(_clarification_fixture())
    app._show_state("results")
    app.result_notebook.select(0)
    shot("09_parcial_aclaracion")

    app._render_failure("AdmissionError", "local_budget_exhausted")
    app._show_state("results")
    shot("10_error_recuperacion")

    app._new_investigation()
    shot("11_segunda_investigacion")

    # reopen with a persisted configuration to show continuity
    session_file = Path(tmp.name) / "session.json"
    session = gui.build_session({"free_tier_confirmed": True, "consent_accepted": True})
    try:
        session_store.save(
            {"model": session.model, "free_tier_confirmed": True, "consent_accepted": True,
             "confirmed_at": session.confirmed_at.isoformat()},
            key="SYNTHETIC_NOT_A_REAL_KEY", remember_key=True, path=session_file,
        )
    except session_store.SecureStoreUnavailable:
        session_store.save(
            {"model": session.model, "free_tier_confirmed": True, "consent_accepted": True,
             "confirmed_at": session.confirmed_at.isoformat()},
            key=None, remember_key=False, path=session_file,
        )
    root2 = tk.Tk()
    app2 = gui.App(root2, results_root=Path(tmp.name) / "runs2", session_path=session_file)
    try:
        root2.attributes("-topmost", True)
    except tk.TclError:
        pass
    root2.lift()
    root2.focus_force()
    root2.update()
    path = OUT / "12_reapertura_persistida.png"
    if _grab(root2, path):
        shots.append(str(path.relative_to(ROOT)))
    root2.destroy()

    root.destroy()
    tmp.cleanup()
    print(json.dumps({"screenshots": shots, "count": len(shots),
                      "dpapi_available": session_store.secure_store_available()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
