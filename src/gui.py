"""Tkinter product window over the shared execution service (CF-04).

The GUI is a presentation layer: it validates input with the same adapter,
runs the same service/pipeline and renders the returned RunResult. Opening the
window performs no network request and does not require a key. The API key is
kept only in memory for the live session and is never written to disk.
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

from src.local_explore import LOCAL_LABEL, export_markdown
from src.operation import AdmissionError, Ledger, OperationError, SessionConfig
from src.request_adapter import RequestValidationError, build_request
from src.run_service import PersistenceError, execute_local, execute_request

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_ROOT = PROJECT_ROOT / "results" / "runs"
DATA_ACCESS_OPTIONS = (
    "Por determinar",
    "Solo fuentes públicas",
    "Con permiso declarado",
    "Sin permiso declarado",
    "Otro",
)
CAREER_SUGGESTIONS = (
    "Ingeniería de Sistemas",
    "Ingeniería Industrial",
    "Ingeniería de Software",
    "Ciencia de la Computación",
    "Sin definir",
)
AI_STUDIO_LINKS = (
    ("Proyecto", "https://aistudio.google.com/projects"),
    ("API keys", "https://aistudio.google.com/apikey"),
    ("Límites", "https://aistudio.google.com/rate-limit"),
    ("Uso", "https://aistudio.google.com/usage"),
)


def python_executable(base: Path | str = PROJECT_ROOT) -> Path | None:
    """Return the project's Python interpreter, or None with an actionable diagnostic."""
    root = Path(base)
    for relative in (Path(".venv") / "Scripts" / "python.exe", Path(".venv") / "bin" / "python"):
        candidate = root / relative
        if candidate.is_file():
            return candidate
    return None


def launcher_diagnostic(base: Path | str = PROJECT_ROOT) -> str:
    root = Path(base)
    if python_executable(root) is not None:
        return ""
    return (
        f"No se encontró el entorno virtual en {root / '.venv'}. "
        "Cree el entorno con: uv venv --python 3.12.16 .venv && "
        "uv pip install --python .venv\\Scripts\\python.exe -r requirements.txt"
    )


def _optional(value: str) -> str | None:
    text = (value or "").strip()
    return text or None


def collect_request(form: dict) -> dict:
    """Map the visible form to the shared request contract (unknown means null/[])."""
    months = _optional(form.get("months"))
    budget = _optional(form.get("budget"))
    career = _optional(form.get("career"))
    if career == "Sin definir":
        career = None
    data_access = _optional(form.get("data_access"))
    if data_access == "Por determinar":
        data_access = None
    constraints: list[str] = []
    detail = _optional(form.get("data_detail"))
    if detail:
        constraints.append(detail)
    for item in form.get("constraints") or []:
        if isinstance(item, str) and item.strip() and item.strip() not in constraints:
            constraints.append(item.strip())
    skills = form.get("skills") or []
    if isinstance(skills, str):
        skills = [item.strip() for item in skills.split(",") if item.strip()]
    return build_request(
        form.get("query"),
        career=career,
        skills=skills,
        months=months,
        budget=float(budget) if budget is not None else None,
        hardware=_optional(form.get("hardware")),
        data_constraints=constraints,
        data_access=data_access,
        request_id=form.get("request_id"),
    )


def _safe_http_url(value) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    return value if parsed.scheme in {"http", "https"} and parsed.netloc else None


def build_session(values: dict, *, now=None) -> SessionConfig:
    """Turn raw GUI/CLI text into a typed session without trusting historical quotas."""
    return SessionConfig.from_form(
        model="gemini-3.1-flash-lite",
        rpm=values.get("rpm"),
        tpm=values.get("tpm"),
        daily_margin=values.get("daily_margin"),
        authorized_attempts=values.get("authorized_attempts"),
        free_tier_confirmed=values.get("free_tier_confirmed") is True,
        consent_accepted=values.get("consent_accepted") is True,
        now=now,
    )


class App:
    """Single-window application; requires an existing Tk root."""

    def __init__(self, root, *, results_root: Path | str | None = None, ledger: Ledger | None = None):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.results_root = Path(results_root) if results_root is not None else RESULTS_ROOT
        self.ledger = ledger or Ledger()
        self.session: SessionConfig | None = None
        self._api_key: str | None = None
        self._worker: threading.Thread | None = None
        self._queue: queue.Queue = queue.Queue()
        self._result: dict | None = None
        self._last_request: dict | None = None
        self._running = False

        root.title("ThesisAgent AI")
        root.geometry("1040x760")
        root.minsize(900, 640)
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build()

    # ---------------------------------------------------------------- layout
    def _build(self) -> None:
        tk, ttk = self.tk, self.ttk
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x")
        ttk.Label(header, text="ThesisAgent AI", font=("Segoe UI", 16, "bold")).pack(side="left")
        ttk.Label(
            header, text="Asistente de formulación de propuestas de tesis"
        ).pack(side="left", padx=12)
        ttk.Button(header, text="Configuración", command=self._open_config).pack(side="right")

        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill="both", expand=True, pady=(10, 0))
        self.form_tab = ttk.Frame(self.notebook, padding=10)
        self.result_tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.form_tab, text="Investigación")
        self.notebook.add(self.result_tab, text="Resultado")
        self._build_form()
        self._build_result()

    def _build_form(self) -> None:
        tk, ttk = self.tk, self.ttk
        frame = self.form_tab

        ttk.Label(frame, text="¿Qué te gustaría investigar?").pack(anchor="w")
        query_frame = ttk.Frame(frame)
        query_frame.pack(fill="both", expand=True, pady=(4, 8))
        self.query = tk.Text(query_frame, height=7, wrap="word", undo=True)
        scroll = ttk.Scrollbar(query_frame, orient="vertical", command=self.query.yview)
        self.query.configure(yscrollcommand=scroll.set)
        self.query.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        ttk.Label(frame, text="Contexto opcional (no es un examen)").pack(anchor="w", pady=(4, 2))
        context = ttk.Frame(frame)
        context.pack(fill="x")
        ttk.Label(context, text="Carrera/área").grid(row=0, column=0, sticky="w")
        self.career = ttk.Combobox(context, values=CAREER_SUGGESTIONS, width=28)
        self.career.grid(row=0, column=1, padx=(6, 18), sticky="w")
        ttk.Label(context, text="Plazo (meses)").grid(row=0, column=2, sticky="w")
        self.months = ttk.Entry(context, width=8)
        self.months.grid(row=0, column=3, padx=(6, 18), sticky="w")
        ttk.Label(context, text="Presupuesto S/").grid(row=0, column=4, sticky="w")
        self.budget = ttk.Entry(context, width=10)
        self.budget.grid(row=0, column=5, padx=(6, 0), sticky="w")

        access = ttk.Frame(frame)
        access.pack(fill="x", pady=(6, 2))
        ttk.Label(access, text="Acceso a datos").grid(row=0, column=0, sticky="w")
        self.data_access = ttk.Combobox(access, values=DATA_ACCESS_OPTIONS, width=26)
        self.data_access.grid(row=0, column=1, padx=(6, 10), sticky="w")
        ttk.Label(access, text="Detalle opcional (fuente, restricciones)").grid(row=0, column=2, sticky="w")
        self.detail = ttk.Entry(access, width=40)
        self.detail.grid(row=0, column=3, padx=(6, 0), sticky="we")
        access.columnconfigure(3, weight=1)

        self.advanced_visible = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            frame, text="▸ Habilidades y recursos (opcional)",
            variable=self.advanced_visible, command=self._toggle_advanced,
        ).pack(anchor="w", pady=(6, 0))
        self.advanced = ttk.Frame(frame)
        ttk.Label(self.advanced, text="Habilidades (separadas por coma)").grid(row=0, column=0, sticky="w")
        self.skills = ttk.Entry(self.advanced, width=46)
        self.skills.grid(row=0, column=1, padx=(6, 10), sticky="w")
        ttk.Label(self.advanced, text="Hardware declarado").grid(row=0, column=2, sticky="w")
        self.hardware = ttk.Entry(self.advanced, width=30)
        self.hardware.grid(row=0, column=3, padx=(6, 0), sticky="w")
        self.check_public = tk.BooleanVar(value=False)
        self.check_no_gpu = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.advanced, text="Solo datos públicos", variable=self.check_public).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 0)
        )
        ttk.Checkbutton(self.advanced, text="Sin GPU dedicada", variable=self.check_no_gpu).grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(4, 0)
        )

        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(12, 0))
        self.live_button = ttk.Button(
            actions, text="Analizar mi idea con IA", command=self._start_live
        )
        self.live_button.pack(side="left")
        self.local_button = ttk.Button(
            actions, text="Explorar antecedentes sin IA generativa", command=self._start_local
        )
        self.local_button.pack(side="left", padx=10)
        self.status = ttk.Label(actions, text="Sesión: modo local")
        self.status.pack(side="right")

        ttk.Label(
            frame,
            text=(
                "Corpus acotado a IA, analítica de datos e ingeniería de software.\n"
                "Asistencia preliminar: requiere revisión académica humana externa."
            ),
            foreground="#444444",
        ).pack(anchor="w", pady=(10, 0))

    def _toggle_advanced(self) -> None:
        if self.advanced_visible.get():
            self.advanced.pack(fill="x", pady=(4, 0))
        else:
            self.advanced.pack_forget()

    def _build_result(self) -> None:
        tk, ttk = self.tk, self.ttk
        frame = self.result_tab
        self.result_banner = ttk.Label(frame, text="Aún no hay resultados.", font=("Segoe UI", 11, "bold"))
        self.result_banner.pack(anchor="w")
        self.result_detail = ttk.Label(frame, text="Elige «Explorar antecedentes» o configura una sesión viva.")
        self.result_detail.pack(anchor="w", pady=(2, 8))

        self.result_notebook = ttk.Notebook(frame)
        self.result_notebook.pack(fill="both", expand=True)
        self.summary_text = self._text_tab("Resumen")
        self.task_text = self._text_tab("Tarea")
        self.evidence_frame = ttk.Frame(self.result_notebook, padding=6)
        self.result_notebook.add(self.evidence_frame, text="Evidencia")
        self._build_evidence()
        self.proposal_text = self._text_tab("Propuesta")
        self.validation_text = self._text_tab("Validación")
        self.report_text = self._text_tab("Informe")
        self.activity_text = self._text_tab("Actividad")

        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(8, 0))
        self.export_button = ttk.Button(actions, text="Exportar informe (Markdown)", command=self._export)
        self.export_button.pack(side="left")
        ttk.Button(actions, text="Abrir carpeta de resultados", command=self._open_folder).pack(side="left", padx=10)
        self.retry_button = ttk.Button(actions, text="Complementar y reintentar", command=self._retry_with_answers)
        self.retry_button.pack(side="left")
        self.retry_button.state(["disabled"])

    def _text_tab(self, title: str):
        tk, ttk = self.tk, self.ttk
        frame = ttk.Frame(self.result_notebook, padding=6)
        text = tk.Text(frame, wrap="word", height=10)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        text.configure(state="disabled")
        self.result_notebook.add(frame, text=title)
        return text

    def _build_evidence(self) -> None:
        ttk = self.ttk
        columns = ("id", "title", "year", "score", "url")
        self.evidence_tree = ttk.Treeview(self.evidence_frame, columns=columns, show="headings", height=8)
        for column, heading, width in (
            ("id", "ID", 130), ("title", "Título", 420), ("year", "Año", 60),
            ("score", "Score (no probabilidad)", 120), ("url", "URL", 260),
        ):
            self.evidence_tree.heading(column, text=heading)
            self.evidence_tree.column(column, width=width, anchor="w")
        self.evidence_tree.pack(fill="both", expand=True)
        self.evidence_tree.bind("<Double-1>", self._open_selected_link)
        self.evidence_stats = ttk.Label(self.evidence_frame, text="")
        self.evidence_stats.pack(anchor="w", pady=(6, 0))
        self.lines_text = self.tk.Text(self.evidence_frame, height=4, wrap="word")
        self.lines_text.configure(state="disabled")
        self.lines_text.pack(fill="x", pady=(6, 0))

    # ------------------------------------------------------------- form data
    def form_values(self) -> dict:
        constraints = []
        if self.check_public.get():
            constraints.append("Solo datos públicos")
        if self.check_no_gpu.get():
            constraints.append("Sin GPU dedicada")
        return {
            "query": self.query.get("1.0", "end").strip(),
            "career": self.career.get(),
            "months": self.months.get(),
            "budget": self.budget.get(),
            "data_access": self.data_access.get(),
            "data_detail": self.detail.get(),
            "skills": self.skills.get(),
            "hardware": self.hardware.get(),
            "constraints": constraints,
        }

    # -------------------------------------------------------------- session
    def _open_config(self) -> None:
        if self._running:
            self._message("Configuración bloqueada", "Espera a que termine la ejecución en curso.")
            return
        self._config_window()

    def _config_window(self) -> None:
        tk, ttk = self.tk, self.ttk
        window = tk.Toplevel(self.root)
        window.title("Configuración de sesión viva")
        window.transient(self.root)
        window.grab_set()
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Modelo ratificado: gemini-3.1-flash-lite (solo lectura)").pack(anchor="w")
        ttk.Label(frame, text="Clave de API (enmascarada, solo en memoria)").pack(anchor="w", pady=(8, 2))
        key_entry = ttk.Entry(frame, show="*", width=48)
        key_entry.pack(anchor="w")

        free = tk.BooleanVar(value=False)
        consent = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text="Confirmo plan Free Tier sin facturación", variable=free).pack(anchor="w", pady=(8, 0))
        ttk.Checkbutton(
            frame,
            text="Acepto enviar mi consulta a Google y no incluir datos sensibles",
            variable=consent,
        ).pack(anchor="w")

        fields = ttk.Frame(frame)
        fields.pack(fill="x", pady=(8, 0))
        entries = {}
        for row, (label, key) in enumerate(
            (("RPM efectivo (AI Studio)", "rpm"), ("TPM efectivo (AI Studio)", "tpm"),
             ("Margen diario R verificado", "daily_margin"), ("Intentos autorizados (máx. 18)", "authorized_attempts"))
        ):
            ttk.Label(fields, text=label).grid(row=row, column=0, sticky="w")
            entry = ttk.Entry(fields, width=14)
            entry.grid(row=row, column=1, sticky="w", padx=(8, 20))
            entries[key] = entry
        ttk.Label(
            fields,
            text="No se asumen límites históricos: copia los valores vigentes de AI Studio.",
            foreground="#444444",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))

        links = ttk.Frame(frame)
        links.pack(anchor="w", pady=(8, 0))
        for label, url in AI_STUDIO_LINKS:
            link = ttk.Label(links, text=label, foreground="#0b5394", cursor="hand2")
            link.pack(side="left", padx=(0, 12))
            link.bind("<Button-1>", lambda _event, target=url: webbrowser.open(target))
        ttk.Label(
            frame,
            text=(
                "Verifica proyecto, plan gratuito, límites y uso en AI Studio. No se hace ninguna "
                "comprobación automática de cuota y la clave no se guarda."
            ),
            wraplength=520,
            foreground="#444444",
        ).pack(anchor="w", pady=(6, 0))

        def save() -> None:
            values = {
                "rpm": entries["rpm"].get(),
                "tpm": entries["tpm"].get(),
                "daily_margin": entries["daily_margin"].get(),
                "authorized_attempts": entries["authorized_attempts"].get(),
                "free_tier_confirmed": free.get(),
                "consent_accepted": consent.get(),
            }
            try:
                self._apply_session(values, key_entry.get())
            except OperationError as error:
                self._message("Configuración incompleta", str(error))
                return
            key_entry.delete(0, "end")
            window.destroy()

        ttk.Button(frame, text="Guardar sesión", command=save).pack(anchor="e", pady=(10, 0))

    def _apply_session(self, values: dict, key: str) -> None:
        """Validate the form, keep the key only in memory and update the status line."""
        if not isinstance(key, str) or not key.strip():
            raise OperationError("missing_key")
        session = build_session(values)
        self.session = session
        self._api_key = key.strip()
        self.status.configure(text=f"Sesión viva autorizada ({session.authorized_attempts} intentos)")

    # ---------------------------------------------------------------- running
    def _start_local(self) -> None:
        try:
            request = collect_request(self.form_values())
        except RequestValidationError as error:
            self._message("Revisa tu consulta", error.message)
            return
        self._last_request = request
        self._start_worker(lambda: execute_local(request, results_root=self.results_root))

    def _start_live(self) -> None:
        if self.session is None or not self._api_key:
            self._message("Sesión viva no configurada", "Abre Configuración y confirma el preflight antes de usar IA.")
            return
        try:
            request = collect_request(self.form_values())
        except RequestValidationError as error:
            self._message("Revisa tu consulta", error.message)
            return
        key = self._api_key
        session = self.session

        def job():
            from openai import OpenAI

            from src.m01 import BASE_URL

            client = OpenAI(api_key=key, base_url=BASE_URL)
            try:
                return execute_request(
                    request,
                    client=client,
                    results_root=self.results_root,
                    live_session=session,
                    ledger=self.ledger,
                )
            finally:
                try:
                    client.close()
                except Exception:  # noqa: BLE001
                    pass

        self._last_request = request
        self._start_worker(job)

    def _start_worker(self, job) -> None:
        if self._running:
            return
        self._set_running(True)
        self.result_banner.configure(text="Analizando…")
        self.result_detail.configure(text="Actividad real disponible al terminar la ejecución.")
        self.notebook.select(self.result_tab)

        def run():
            try:
                self._queue.put(("ok", job()))
            except (AdmissionError, PersistenceError, OperationError, RequestValidationError) as error:
                self._queue.put(("error", f"{type(error).__name__}: {error}"))
            except Exception as error:  # noqa: BLE001
                self._queue.put(("error", f"Error inesperado: {type(error).__name__}"))

        self._worker = threading.Thread(target=run, daemon=True)
        self._worker.start()
        self.root.after(120, self._poll)

    def _poll(self) -> None:
        try:
            kind, payload = self._queue.get_nowait()
        except queue.Empty:
            if self._running:
                self.root.after(120, self._poll)
            return
        self._set_running(False)
        if kind == "ok":
            self._result = payload
            self._render(payload)
        else:
            self.result_banner.configure(text="Error")
            self.result_detail.configure(text=payload)
            self._write(self.summary_text, payload)

    def _set_running(self, running: bool) -> None:
        self._running = running
        state = ["disabled"] if running else ["!disabled"]
        for button in (self.live_button, self.local_button, self.export_button):
            button.state(state)

    def _on_close(self) -> None:
        if self._running:
            if not self._message_yes_no(
                "Ejecución en curso",
                "Hay una ejecución en curso. ¿Esperar a que termine antes de cerrar?",
            ):
                self.root.destroy()
            return
        self.root.destroy()

    # ---------------------------------------------------------------- render
    def _write(self, widget, text: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _render(self, result: dict) -> None:
        status = result.get("status")
        mode = result.get("mode")
        self.result_banner.configure(text=f"Estado: {status}" + (" · exploración local" if mode else ""))
        detail = result.get("close_reason") or ""
        if mode == "local_retrieval":
            detail = LOCAL_LABEL
        self.result_detail.configure(text=detail)
        self._render_summary(result)
        self._render_task(result)
        self._render_evidence(result)
        self._render_proposal(result)
        self._render_validation(result)
        self._render_report(result)
        self._render_activity(result)
        needs_answers = status == "NEEDS_CLARIFICATION"
        self.retry_button.state(["!disabled"] if needs_answers else ["disabled"])
        if needs_answers:
            self.result_detail.configure(
                text="Hay preguntas reales pendientes. Complétalas y reintenta con un nuevo intento explícito."
            )

    def _render_summary(self, result: dict) -> None:
        metrics = result.get("metrics") or {}
        lines = [
            f"Estado: {result.get('status')}",
            f"Motivo: {result.get('close_reason')}",
            f"Modo: {result.get('mode') or 'pipeline'}",
        ]
        if result.get("label"):
            lines.append(f"Aviso: {result['label']}")
        if metrics:
            lines.append(
                f"Intentos de API: {metrics.get('llm_calls')} / {metrics.get('max_calls')} · "
                f"Sesiones: {metrics.get('sessions')}"
            )
            if metrics.get("usage_report"):
                lines.append(
                    f"Tokens reportados: {metrics.get('tokens_reported')} "
                    f"(reporte {metrics.get('usage_report')})"
                )
            lines.append("La cuota real del proveedor no se verifica automáticamente; consulta AI Studio.")
        if result.get("storage"):
            storage = result["storage"]
            lines.append(f"Guardado: {'OK' if storage.get('ok') else 'con errores'} · {storage.get('run_dir')}")
            for error in storage.get("errors") or []:
                lines.append(f"  - {error}")
        lines.append("")
        lines.extend(f"- {item}" for item in (result.get("limitations") or []))
        self._write(self.summary_text, "\n".join(lines))

    def _render_task(self, result: dict) -> None:
        task = result.get("task")
        if not task:
            self._write(self.task_text, "No se produjo TaskSpec en esta ejecución.")
            return
        lines = [
            f"Interés: {task.get('research_interest')}",
            f"Alcance: {task.get('scope')}",
            "",
            "Desconocidos:",
        ]
        lines.extend(f"- {item}" for item in task.get("unknowns") or [])
        lines.append("")
        lines.append("Preguntas de aclaración:")
        lines.extend(f"- {item}" for item in task.get("clarification_questions") or [])
        lines.append("")
        lines.append(f"Restricciones: {json.dumps(task.get('constraints'), ensure_ascii=False)}")
        self._write(self.task_text, "\n".join(lines))

    def _render_evidence(self, result: dict) -> None:
        for item in self.evidence_tree.get_children():
            self.evidence_tree.delete(item)
        evidence = result.get("evidence") or {}
        documents = evidence.get("documents") or result.get("documents") or []
        for doc in documents:
            self.evidence_tree.insert(
                "", "end",
                values=(doc.get("document_id"), doc.get("title"), doc.get("year"),
                        doc.get("score"), doc.get("url")),
            )
        statistics = evidence.get("statistics") or result.get("statistics") or {}
        self.evidence_stats.configure(
            text=(
                f"Documentos: {len(documents)} · Corpus: {statistics.get('corpus')} · "
                f"Consulta: {statistics.get('topic')} · Score léxico, no probabilidad."
            )
        )
        lines = evidence.get("research_lines") or result.get("research_lines") or []
        if lines:
            body = "Líneas preliminares (no son citas ni reconocimiento oficial):\n" + "\n".join(
                f"- {line.get('line_id')}: {line.get('name')}" for line in lines
            )
        else:
            body = "Sin líneas de investigación preliminares disponibles."
        self._write(self.lines_text, body)

    def _render_proposal(self, result: dict) -> None:
        draft = result.get("draft") or {}
        selected = draft.get("selected")
        if not selected:
            self._write(self.proposal_text, "No se seleccionó una propuesta completa (selected=null).")
            return
        lines = []
        for key, label in (
            ("title", "Título"), ("question", "Pregunta"), ("objective", "Objetivo"),
            ("methodology", "Metodología"), ("data_requirements", "Datos requeridos"),
            ("evaluation_metrics", "Métricas"), ("plan", "Cronograma"),
            ("reference_ids", "Referencias"), ("limitations", "Limitaciones"),
        ):
            lines.append(f"{label}: {selected.get(key)}")
        self._write(self.proposal_text, "\n".join(lines))

    def _render_validation(self, result: dict) -> None:
        validation = result.get("validation")
        if validation is None:
            self._write(self.validation_text, "Validación no ejecutada.")
            return
        lines = [f"Estado: {validation.get('status')}", ""]
        for finding in validation.get("findings") or []:
            if isinstance(finding, dict):
                lines.append(
                    f"[{finding.get('severity')}] {finding.get('code')} "
                    f"({finding.get('field')}): {finding.get('action') or finding.get('message')}"
                )
        self._write(self.validation_text, "\n".join(lines))

    def _render_report(self, result: dict) -> None:
        report = result.get("report")
        if not report and result.get("mode") == "local_retrieval":
            report = export_markdown(result)
        self._write(self.report_text, report or "Sin informe.")

    def _render_activity(self, result: dict) -> None:
        lines = []
        for attempt in result.get("attempts") or []:
            lines.append(
                f"Intento {attempt.get('attempt_index')} · fase {attempt.get('phase')} · "
                f"HTTP {attempt.get('http_status')} · {attempt.get('error_type') or 'ok'} · "
                f"{attempt.get('payload_bytes')} bytes"
            )
        if not lines:
            lines.append("Sin intentos HTTP en esta ejecución.")
        self._write(self.activity_text, "\n".join(lines))

    # ---------------------------------------------------------------- actions
    def _retry_with_answers(self) -> None:
        if not self._last_request or not self._result:
            return
        questions = (self._result.get("task") or {}).get("clarification_questions") or []
        if not questions:
            return
        answers = self._prompt_answers(questions)
        if answers is None:
            return
        base = self._last_request["query"]
        query = f"{base}\n\nAclaraciones:\n{answers}"
        self.query.delete("1.0", "end")
        self.query.insert("1.0", query)
        self._start_local() if self._result.get("mode") == "local_retrieval" else self._start_live()

    def _prompt_answers(self, questions: list[str]) -> str | None:
        tk, ttk = self.tk, self.ttk
        window = tk.Toplevel(self.root)
        window.title("Aclaraciones")
        window.transient(self.root)
        window.grab_set()
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Responde solo lo que quieras; el texto se añadirá a tu consulta.").pack(anchor="w")
        ttk.Label(frame, text="\n".join(f"- {q}" for q in questions), wraplength=520).pack(anchor="w", pady=6)
        answers = tk.Text(frame, height=8, wrap="word")
        answers.pack(fill="both", expand=True)
        outcome = {"value": None}

        def accept() -> None:
            outcome["value"] = answers.get("1.0", "end").strip()
            window.destroy()

        ttk.Button(frame, text="Aceptar", command=accept).pack(anchor="e", pady=(8, 0))
        self.root.wait_window(window)
        return outcome["value"]

    def _export(self) -> None:
        from tkinter import filedialog

        if not self._result:
            self._message("Sin resultados", "Ejecuta una consulta antes de exportar.")
            return
        is_local = self._result.get("mode") == "local_retrieval"
        content = export_markdown(self._result) if is_local else (self._result.get("report") or "")
        default = "antecedentes.md" if is_local else "informe.md"
        path = filedialog.asksaveasfilename(
            title="Exportar informe",
            defaultextension=".md",
            initialfile=default,
            filetypes=[("Markdown", "*.md"), ("Todos", "*.*")],
        )
        if not path:
            return
        try:
            write_markdown(path, content)
        except OSError as error:
            self._message("No se pudo exportar", str(error))
            return
        self._message("Exportado", f"Informe guardado en:\n{path}")

    def _open_folder(self) -> None:
        if not self._result or not self._result.get("storage", {}).get("run_dir"):
            self._message("Sin carpeta", "Todavía no hay una ejecución guardada.")
            return
        directory = self._result["storage"]["run_dir"]
        try:
            if hasattr(os, "startfile"):
                os.startfile(directory)  # type: ignore[attr-defined]
            else:
                webbrowser.open(Path(directory).as_uri())
        except OSError as error:
            self._message("No se pudo abrir", str(error))

    def _open_selected_link(self, _event=None) -> None:
        selection = self.evidence_tree.selection()
        if not selection:
            return
        url = _safe_http_url(self.evidence_tree.item(selection[0], "values")[4])
        if url:
            webbrowser.open(url)

    # ---------------------------------------------------------------- helpers
    def _message(self, title: str, text: str) -> None:
        from tkinter import messagebox

        messagebox.showinfo(title, text, parent=self.root)

    def _message_yes_no(self, title: str, text: str) -> bool:
        from tkinter import messagebox

        return bool(messagebox.askyesno(title, text, parent=self.root))


def write_markdown(path: str | Path, content: str) -> Path:
    """UTF-8 export with a sibling temp file and replace."""
    target = Path(path)
    tmp = target.with_name(f".{target.name}.tmp")
    try:
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return target


def launch(argv=None) -> int:
    """Start the Tk event loop; return a diagnosable exit code when Tk is absent."""
    try:
        import tkinter as tk
    except ImportError:
        print("Tkinter no está disponible en este intérprete. Use el Python ratificado con Tk.", file=sys.stderr)
        return 2
    try:
        root = tk.Tk()
    except tk.TclError as error:
        print(f"No se pudo iniciar la interfaz gráfica: {error}", file=sys.stderr)
        return 2
    App(root)
    root.mainloop()
    return 0
