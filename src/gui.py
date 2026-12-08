"""Tkinter product window over the shared execution service (CF-04).

The GUI is a presentation layer: it validates input with the same adapter,
runs the same service/pipeline and renders the returned RunResult. Opening the
window performs no network request and does not require a key. The API key can
be kept in memory or, if the student opts in, protected by the Windows DPAPI
store; it is never written in plaintext.
"""

from __future__ import annotations

import os
import queue
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

from src import session_store
from src.local_explore import LOCAL_LABEL, export_markdown
from src.operation import AdmissionError, Ledger, LedgerError, OperationError, SessionConfig
from src.request_adapter import RequestValidationError, build_request
from src.run_service import PersistenceError, execute_local, execute_request

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_ROOT = PROJECT_ROOT / "results" / "runs"
CORPUS_INFO = (
    "119 documentos del snapshot 2026-11-30: 105 artículos de OpenAlex y 14 tesis "
    "de ALICIA/UNI, acotados a IA, analítica de datos e ingeniería de software. "
    "73 registros no tienen resumen; se conservan sin imputación. La búsqueda es "
    "léxica (TF-IDF) y no consulta internet ni bases bibliográficas en vivo. "
    "No es una revisión sistemática ni demuestra pertinencia o calidad científica."
)
STATUS_LABELS = {
    "SUCCESS": "Propuesta preliminar lista",
    "PARTIAL": "Resultado parcial",
    "NEEDS_CLARIFICATION": "Necesitamos más información",
    "FAILED": "No se pudo completar",
    "LOCAL": "Antecedentes documentales",
}
REASON_LABELS = {
    "completed": "La propuesta superó los controles internos.",
    "needs_clarification": "Responde las preguntas para continuar.",
    "task_spec_missing": "No se pudo interpretar la idea; revisa el texto o usa la recuperación local.",
    "insufficient_evidence": "La colección no cubre suficientes aspectos de esta idea.",
    "report_integrity_failed": "El control final no aprobó el informe; revisa las limitaciones.",
    "report_integrity_unavailable": "No se pudo verificar el informe; revisa las limitaciones.",
    "local_exploration": LOCAL_LABEL,
}
STAGE_LABELS = {
    "task_specification": "Entendiendo tu idea",
    "grounding_preventive": "Revisando restricciones",
    "evidence_retrieval": "Buscando antecedentes",
    "camel_dialogue": "Elaborando la propuesta",
    "validation_initial": "Validando la propuesta",
    "grounding_corrective": "Ajustando la propuesta",
    "report_generation": "Redactando el informe",
    "final_control": "Verificando el informe",
    "pipeline": "Finalizando",
    "provider_request": "Consultando al proveedor",
}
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
    """Turn the two confirmations into a typed session; limits are internal."""
    return SessionConfig.from_form(
        model="gemini-3.1-flash-lite",
        free_tier_confirmed=values.get("free_tier_confirmed") is True,
        consent_accepted=values.get("consent_accepted") is True,
        now=now,
    )


class App:
    """Single-window application; requires an existing Tk root."""

    def __init__(self, root, *, results_root: Path | str | None = None, ledger: Ledger | None = None,
                 session_path: Path | str | None = None):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.results_root = Path(results_root) if results_root is not None else RESULTS_ROOT
        self.ledger = ledger or Ledger()
        self.session_path = Path(session_path) if session_path is not None else None
        self.session: SessionConfig | None = None
        self._api_key: str | None = None
        self._store_error: str | None = None
        self._worker: threading.Thread | None = None
        self._queue: queue.Queue = queue.Queue()
        self._result: dict | None = None
        self._last_request: dict | None = None
        self._running = False
        self._activity_events: list[dict] = []

        root.title("ThesisAgent AI")
        root.geometry("1040x760")
        root.minsize(900, 640)
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        style = ttk.Style(root)
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"))
        self._build()
        self._load_saved_session()

    def _load_saved_session(self) -> None:
        config, key, error = session_store.load(self.session_path)
        self._store_error = error
        if config:
            try:
                self.session = session_store.session_from_config(config)
            except (OperationError, ValueError):
                self.session = None
        if key:
            self._api_key = key
        if self.session and self._api_key:
            self.status.configure(text="Sesión viva lista · clave protegida por el sistema")
        elif self.session:
            self.status.configure(text="Configuración recordada · falta la clave")
        elif error == "store_corrupt":
            self.status.configure(text="Configuración guardada ilegible · modo local")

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
        query_frame.pack(fill="x", pady=(4, 8))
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
        ttk.Label(access, text="Detalle (fuente/restricciones)").grid(row=0, column=2, sticky="w")
        self.detail = ttk.Entry(access, width=26)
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
        ttk.Label(self.advanced, text="Hardware declarado").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.hardware = ttk.Entry(self.advanced, width=40)
        self.hardware.grid(row=1, column=1, padx=(6, 10), sticky="w", pady=(4, 0))
        self.check_public = tk.BooleanVar(value=False)
        self.check_no_gpu = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.advanced, text="Solo datos públicos", variable=self.check_public).grid(
            row=2, column=0, sticky="w", pady=(4, 0)
        )
        ttk.Checkbutton(self.advanced, text="Sin GPU dedicada", variable=self.check_no_gpu).grid(
            row=2, column=1, sticky="w", pady=(4, 0)
        )

        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(12, 0))
        self.live_button = ttk.Button(
            actions, text="Analizar mi idea", command=self._start_live, style="Primary.TButton"
        )
        self.live_button.pack(side="left")
        self.local_button = ttk.Button(
            actions, text="Explorar antecedentes documentales", command=self._start_local
        )
        self.local_button.pack(side="left", padx=10)
        self.status = ttk.Label(actions, text="Sesión: modo local")
        self.status.pack(side="right")

        ttk.Label(
            frame,
            text=(
                "La exploración documental solo recupera antecedentes del corpus: no genera propuesta, "
                "no valida una tesis y no llama a un modelo."
            ),
            foreground="#444444",
            wraplength=900,
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            frame,
            text=(
                "Colección acotada: 119 documentos (OpenAlex y ALICIA/UNI), snapshot 2026-11-30, "
                "sin búsqueda bibliográfica en tiempo real.\n"
                "Asistencia preliminar: requiere revisión académica humana externa."
            ),
            foreground="#444444",
        ).pack(anchor="w", pady=(8, 0))
        ttk.Button(
            frame, text="¿Qué incluye la colección documental?", command=self._show_corpus_info
        ).pack(anchor="w", pady=(4, 0))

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
        self.result_detail = ttk.Label(frame, text="Escribe tu idea y pulsa «Analizar mi idea», o explora antecedentes sin IA.")
        self.result_detail.pack(anchor="w", pady=(2, 8))

        self.result_notebook = ttk.Notebook(frame)
        self.result_notebook.pack(fill="both", expand=True)
        self.summary_text = self._text_tab("Resumen")
        self.task_text = self._text_tab("Interpretación")
        self.evidence_frame = ttk.Frame(self.result_notebook, padding=6)
        self.result_notebook.add(self.evidence_frame, text="Antecedentes")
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
        window.title("Configuración de la sesión")
        window.transient(self.root)
        window.grab_set()
        frame = ttk.Frame(window, padding=14)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame, text="Solo necesitas tu clave y dos confirmaciones. Los límites de uso se gestionan automáticamente.",
            wraplength=560,
        ).pack(anchor="w")
        ttk.Label(frame, text="Modelo: gemini-3.1-flash-lite (ratificado, solo lectura)").pack(anchor="w", pady=(8, 0))
        ttk.Label(frame, text="Clave de API (enmascarada)").pack(anchor="w", pady=(8, 2))
        key_entry = ttk.Entry(frame, show="*", width=52)
        key_entry.pack(anchor="w")
        stored = bool(self._api_key)
        stored_label = ttk.Label(
            frame,
            text=(
                "Hay una clave guardada en este equipo. Escribe otra para reemplazarla o usa «Eliminar clave»."
                if stored else "La clave se mantiene en memoria salvo que elijas recordarla."
            ),
            foreground="#444444",
        )
        stored_label.pack(anchor="w", pady=(2, 0))

        free = tk.BooleanVar(value=bool(self.session and self.session.free_tier_confirmed))
        consent = tk.BooleanVar(value=bool(self.session and self.session.consent_accepted))
        ttk.Checkbutton(frame, text="Confirmo plan Free Tier sin facturación", variable=free).pack(anchor="w", pady=(8, 0))
        ttk.Checkbutton(
            frame,
            text="Acepto enviar mi consulta a Google y no incluir datos sensibles",
            variable=consent,
        ).pack(anchor="w")

        remember = tk.BooleanVar(value=stored and session_store.secure_store_available())
        remember_box = ttk.Checkbutton(
            frame,
            text="Recordar la clave en este equipo (almacén seguro de Windows)",
            variable=remember,
        )
        remember_box.pack(anchor="w", pady=(6, 0))
        if not session_store.secure_store_available():
            remember_box.state(["disabled"])
            ttk.Label(
                frame,
                text="El almacén seguro del sistema no está disponible; la clave quedará solo en memoria.",
                foreground="#a15c00",
            ).pack(anchor="w")

        links = ttk.Frame(frame)
        links.pack(anchor="w", pady=(8, 0))
        for label, url in AI_STUDIO_LINKS:
            link = ttk.Label(links, text=label, foreground="#0b5394", cursor="hand2")
            link.pack(side="left", padx=(0, 12))
            link.bind("<Button-1>", lambda _event, target=url: webbrowser.open(target))
        ttk.Label(
            frame,
            text=(
                "Puedes comprobar proyecto, plan y uso en AI Studio. La aplicación no verifica la cuota real "
                "del proveedor ni guarda la clave en texto plano."
            ),
            wraplength=560,
            foreground="#444444",
        ).pack(anchor="w", pady=(6, 0))

        def save() -> None:
            values = {"free_tier_confirmed": free.get(), "consent_accepted": consent.get()}
            key = key_entry.get().strip() or self._api_key
            if not key:
                self._message("Falta la clave", "Introduce tu clave de Gemini para usar el modo vivo.")
                return
            try:
                session = build_session(values)
            except OperationError as error:
                self._message("Configuración incompleta", self._friendly_error(error))
                return
            try:
                session_store.save(
                    {
                        "model": session.model,
                        "free_tier_confirmed": True,
                        "consent_accepted": True,
                        "confirmed_at": session.confirmed_at.isoformat(),
                    },
                    key=key,
                    remember_key=bool(remember.get()),
                    path=self.session_path,
                )
            except session_store.SecureStoreUnavailable:
                session_store.save(
                    {
                        "model": session.model,
                        "free_tier_confirmed": True,
                        "consent_accepted": True,
                        "confirmed_at": session.confirmed_at.isoformat(),
                    },
                    key=None,
                    remember_key=False,
                    path=self.session_path,
                )
                self._message(
                    "Clave solo en memoria",
                    "El almacén seguro no está disponible. La configuración se guardó, pero la clave se usará solo en esta sesión.",
                )
            self._apply_session(values, key)
            key_entry.delete(0, "end")
            window.destroy()

        def delete_key() -> None:
            session_store.clear_key(self.session_path)
            self.status.configure(text="Sesión viva lista · clave en memoria")
            remember.set(False)
            self._message("Clave eliminada", "La clave guardada en el sistema fue eliminada. La copia en memoria se conserva hasta cerrar la aplicación.")

        def delete_all() -> None:
            session_store.delete(self.session_path)
            self.session = None
            self._api_key = None
            self.status.configure(text="Sesión: modo local")
            window.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Guardar", command=save, style="Primary.TButton").pack(side="right")
        ttk.Button(buttons, text="Eliminar clave guardada", command=delete_key).pack(side="left")
        ttk.Button(buttons, text="Eliminar configuración", command=delete_all).pack(side="left", padx=8)

    def _apply_session(self, values: dict, key: str) -> None:
        """Validate confirmations, keep the key by reference and update the status line."""
        if not isinstance(key, str) or not key.strip():
            raise OperationError("missing_key")
        session = build_session(values)
        self.session = session
        self._api_key = key.strip()
        self.status.configure(text="Sesión viva lista")

    # ---------------------------------------------------------------- running
    def _start_local(self) -> None:
        try:
            request = collect_request(self.form_values())
        except RequestValidationError as error:
            self._message("Revisa tu consulta", self._friendly_error(error))
            return
        self._last_request = request

        def job():
            return execute_local(request, results_root=self.results_root)

        self._start_worker(job, initial_activity="Recuperando antecedentes del corpus local…")

    def _start_live(self) -> None:
        if self.session is None or not self._api_key:
            self._open_config()
            return
        try:
            request = collect_request(self.form_values())
        except RequestValidationError as error:
            self._message("Revisa tu consulta", self._friendly_error(error))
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
                    config={"trace_observer": self._queue_activity},
                )
            finally:
                try:
                    client.close()
                except Exception:  # noqa: BLE001
                    pass

        self._last_request = request
        self._start_worker(job, initial_activity="Preparando la consulta…")

    def _queue_activity(self, event: dict) -> None:
        self._queue.put(("activity", event))

    def _start_worker(self, job, *, initial_activity: str = "Preparando la ejecución…") -> None:
        if self._running:
            return
        self._reset_result_view(initial_activity)
        self._set_running(True)
        self.notebook.select(self.result_tab)

        def run():
            try:
                self._queue.put(("ok", job()))
            except (AdmissionError, PersistenceError, OperationError, RequestValidationError) as error:
                self._queue.put(("error", (type(error).__name__, str(error))))
            except Exception as error:  # noqa: BLE001
                self._queue.put(("error", (type(error).__name__, "Error inesperado")))

        self._worker = threading.Thread(target=run, daemon=True)
        self._worker.start()
        self.root.after(120, self._poll)

    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "activity":
                    self._append_activity(payload)
                    continue
                self._set_running(False)
                if kind == "ok":
                    self._result = payload
                    self._render(payload)
                else:
                    name, detail = payload
                    self.result_banner.configure(text="No se pudo completar")
                    self.result_detail.configure(text=self._friendly_error(name, detail))
                    self._append_activity(
                        {"stage": "diagnostic", "summary": f"Detalle técnico: {name}", "status": "error"}
                    )
                return
        except queue.Empty:
            pass
        if self._running:
            self.root.after(120, self._poll)

    def _set_running(self, running: bool) -> None:
        self._running = running
        state = ["disabled"] if running else ["!disabled"]
        for button in (self.live_button, self.local_button):
            button.state(state)
        if running:
            self.export_button.state(["disabled"])
        elif self._result:
            self.export_button.state(["!disabled"])

    def _on_close(self) -> None:
        if self._running:
            if not self._message_yes_no(
                "Ejecución en curso",
                "Hay una ejecución en curso. ¿Esperar a que termine antes de cerrar?",
            ):
                self._api_key = None
                self.root.destroy()
            return
        self._api_key = None
        self.root.destroy()

    def _reset_result_view(self, initial_activity: str) -> None:
        self._result = None
        self._activity_events = []
        self.result_banner.configure(text="Analizando…")
        self.result_detail.configure(text=initial_activity)
        for widget in (self.summary_text, self.task_text, self.proposal_text,
                       self.validation_text, self.report_text, self.activity_text):
            self._write(widget, "")
        for item in self.evidence_tree.get_children():
            self.evidence_tree.delete(item)
        self.evidence_stats.configure(text="")
        self._write(self.lines_text, "")
        self.retry_button.state(["disabled"])
        self.export_button.state(["disabled"])
        self._append_activity({"stage": "pipeline", "summary": initial_activity, "status": "running"})

    def _append_activity(self, event: dict) -> None:
        if not isinstance(event, dict):
            return
        self._activity_events.append(event)
        stage = str(event.get("stage") or "pipeline")
        summary = str(event.get("summary") or "")
        status = str(event.get("status") or "")
        label = STAGE_LABELS.get(stage, stage.replace("_", " ").capitalize())
        self.result_detail.configure(text=f"{label}…")
        line = f"{label}: {summary}" + (f" [{status}]" if status else "")
        current = self.activity_text.get("1.0", "end").strip()
        text = f"{current}\n{line}" if current else line
        self._write(self.activity_text, text)
        self.activity_text.see("end")

    # ---------------------------------------------------------------- render
    def _write(self, widget, text: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _render(self, result: dict) -> None:
        status = result.get("status")
        mode = result.get("mode")
        if mode == "local_retrieval":
            self.result_banner.configure(text="Antecedentes documentales")
            self.result_detail.configure(text=LOCAL_LABEL)
        else:
            self.result_banner.configure(text=STATUS_LABELS.get(status, "Resultado"))
            reason = result.get("close_reason") or ""
            self.result_detail.configure(text=REASON_LABELS.get(reason, "Revisa el resumen y las limitaciones."))
        self._render_summary(result)
        self._render_task(result)
        self._render_evidence(result)
        self._render_proposal(result)
        self._render_validation(result)
        self._render_report(result)
        self._render_activity(result)
        needs_answers = status == "NEEDS_CLARIFICATION"
        self.retry_button.state(["!disabled"] if needs_answers else ["disabled"])
        self.export_button.state(["!disabled"])
        if needs_answers:
            self.result_detail.configure(
                text="Hay preguntas reales pendientes. Complétalas y pulsa «Complementar y reintentar»."
            )

    def _render_summary(self, result: dict) -> None:
        metrics = result.get("metrics") or {}
        evidence = result.get("evidence") or {}
        statistics = evidence.get("statistics") or result.get("statistics") or {}
        corpus = statistics.get("corpus") or {}
        status = result.get("status")
        lines = [
            f"Resultado: {STATUS_LABELS.get(status, status)}",
            f"Qué significa: {REASON_LABELS.get(result.get('close_reason') or '', 'Revisa las limitaciones.')}",
            f"Colección: 119 documentos del snapshot 2026-11-30 (OpenAlex y ALICIA/UNI); "
            f"sin búsqueda bibliográfica en tiempo real.",
        ]
        if result.get("label"):
            lines.append(f"Aviso: {result['label']}")
        if metrics:
            lines.append(
                f"Uso de esta investigación: {metrics.get('llm_calls')} intentos de API · "
                f"{metrics.get('sessions')} sesión(es) de diálogo"
            )
            if metrics.get("usage_report"):
                lines.append(
                    f"Tokens reportados: {metrics.get('tokens_reported')} "
                    f"(reporte {metrics.get('usage_report')})"
                )
            lines.append("La cuota real del proveedor no se verifica automáticamente.")
        if result.get("storage"):
            storage = result["storage"]
            lines.append(
                "Resultados guardados: " + (storage.get("run_dir") or "No se pudo guardar la carpeta")
            )
            for error in storage.get("errors") or []:
                lines.append(f"  - No se pudo guardar: {error}")
        lines.append("")
        lines.extend(f"- {item}" for item in (result.get("limitations") or []))
        self._write(self.summary_text, "\n".join(lines))

    def _render_task(self, result: dict) -> None:
        task = result.get("task")
        if not task:
            self._write(self.task_text, "No se pudo interpretar tu idea en esta ejecución.")
            return
        constraints = task.get("constraints") or {}
        constraint_bits = []
        if constraints.get("months") is not None:
            constraint_bits.append(f"{constraints['months']} meses")
        if constraints.get("budget") is not None:
            constraint_bits.append(f"presupuesto S/{constraints['budget']}")
        if constraints.get("data_access"):
            constraint_bits.append(str(constraints["data_access"]))
        for item in constraints.get("data_constraints") or []:
            if isinstance(item, str) and item.strip():
                constraint_bits.append(item.strip())
        lines = [
            f"Tema interpretado: {task.get('research_interest')}",
            f"Alcance: {task.get('scope')}",
            f"Restricciones declaradas: {', '.join(constraint_bits) if constraint_bits else 'ninguna explícita'}",
            "",
            "Aspectos por definir:",
        ]
        lines.extend(f"- {item}" for item in task.get("unknowns") or [])
        lines.append("")
        lines.append("Preguntas para continuar:")
        lines.extend(f"- {item}" for item in task.get("clarification_questions") or [])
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
        corpus = statistics.get("corpus") or {}
        topic = statistics.get("topic") or {}
        corpus_count = corpus.get("document_count", 119)
        matched = topic.get("matched_count")
        matched_text = f"{matched}/{corpus_count}" if isinstance(matched, int) else "no informado"
        self.evidence_stats.configure(
            text=(
                f"Documentos mostrados: {len(documents)} · Colección: {corpus_count} documentos "
                f"(snapshot 2026-11-30) · Coincidencias léxicas en la colección: {matched_text}. "
                "El score ordena coincidencias; no es probabilidad ni mide calidad científica."
            )
        )
        lines = evidence.get("research_lines") or result.get("research_lines") or []
        if lines:
            body = "Líneas preliminares de la FIIS (contexto, no citas ni reconocimiento oficial):\n" + "\n".join(
                f"- {line.get('name')}" for line in lines
            )
        else:
            body = "Sin líneas de investigación preliminares disponibles."
        self._write(self.lines_text, body)

    def _render_proposal(self, result: dict) -> None:
        draft = result.get("draft") or {}
        selected = draft.get("selected")
        if not selected:
            self._write(self.proposal_text, "No se generó una propuesta completa en esta ejecución.")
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
            self._write(self.validation_text, "La validación no se ejecutó en esta investigación.")
            return
        status_labels = {"PASS": "Aprobada por los controles", "REVISE": "Requiere ajustes",
                         "INSUFFICIENT": "Evidencia insuficiente"}
        severity_labels = {"CRITICAL": "Crítico", "WARNING": "Advertencia", "INFO": "Información"}
        lines = [f"Resultado: {status_labels.get(validation.get('status'), validation.get('status'))}", ""]
        for finding in validation.get("findings") or []:
            if isinstance(finding, dict):
                severity = severity_labels.get(finding.get("severity"), finding.get("severity"))
                field = str(finding.get("field") or "").replace("selected.", "").replace("_", " ")
                detail = finding.get("action") or finding.get("message") or ""
                lines.append(f"[{severity}] {field}: {detail}")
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

        content, default = self.export_content()
        if content is None:
            self._message("Sin resultados", "Ejecuta una consulta antes de exportar.")
            return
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

    def export_content(self) -> tuple[str | None, str]:
        """Return the visible execution's report and a safe default filename."""
        if not self._result:
            return None, "informe.md"
        if self._result.get("mode") == "local_retrieval":
            return export_markdown(self._result), "antecedentes.md"
        return self._result.get("report") or "", "informe.md"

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
    def _friendly_error(self, error, detail: str | None = None) -> str:
        if isinstance(error, str):
            name, text = error, (detail or "")
        else:
            name = type(error).__name__
            text = getattr(error, "message", str(error))
        if name == "AdmissionError":
            if "local_budget_exhausted" in text:
                return (
                    "Se alcanzó el límite local de uso de las últimas 24 horas. "
                    "Tus resultados anteriores se conservan; puedes seguir explorando antecedentes."
                )
            if "session_not_confirmed" in text:
                return "La sesión no está confirmada. Revisa la configuración una vez."
            return "No hay capacidad local disponible en este momento. Los resultados anteriores se conservan."
        if name == "PersistenceError":
            return "No se pudieron guardar los resultados. Revisa los permisos de la carpeta de la aplicación."
        if name == "OperationError":
            return "Falta completar la configuración de la sesión."
        if name == "RequestValidationError":
            return "Revisa la consulta o los campos marcados."
        if name == "LedgerError":
            return "No se pudo verificar el consumo local. No se reinició el registro; revisa el detalle técnico."
        return "Ocurrió un problema inesperado. El detalle técnico está en la pestaña Actividad."

    def _show_corpus_info(self) -> None:
        self._message("Colección documental", CORPUS_INFO)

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
