"""Offline GUI smoke: local exploration, worker, render and export without a provider."""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tkinter as tk  # noqa: E402

from src import gui  # noqa: E402


def main() -> int:
    out = ROOT / "results" / "qa" / "gui_smoke.json"
    with tempfile.TemporaryDirectory() as td:
        root = tk.Tk()
        root.withdraw()
        app = gui.App(root, results_root=td)
        app.query.insert("1.0", "Quiero investigar IA aplicada al tráfico con datos públicos")
        app.months.insert(0, "4")
        app.budget.insert(0, "0")
        app.data_access.set("Solo fuentes públicas")
        app._start_local()
        deadline = time.time() + 60
        while app._running and time.time() < deadline:
            root.update()
            time.sleep(0.05)
        root.update()
        result = app._result or {}
        exported = Path(td) / "export.md"
        gui.write_markdown(exported, gui.export_markdown(result) if result.get("mode") == "local_retrieval" else "")
        summary = {
            "mode": "offline_gui_smoke",
            "status": result.get("status"),
            "local_mode": result.get("mode"),
            "documents": len((result.get("evidence") or {}).get("documents") or []),
            "llm_calls": result.get("llm_calls", (result.get("metrics") or {}).get("llm_calls")),
            "sessions": result.get("sessions", (result.get("metrics") or {}).get("sessions")),
            "evidence_rows": len(app.evidence_tree.get_children()),
            "report_has_label": "Antecedentes documentales" in app.report_text.get("1.0", "end"),
            "export_bytes": exported.stat().st_size if exported.is_file() else 0,
            "storage_ok": bool((result.get("storage") or {}).get("ok")),
            "limitation": "No se abrió una sesión viva ni se consumió Gemini.",
        }
        root.destroy()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["status"] == "PARTIAL" and summary["documents"] == 5 and summary["llm_calls"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
