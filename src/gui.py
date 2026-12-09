"""Tkinter product window over the shared execution service (CF-04).

The GUI is a presentation layer: it validates input with the same adapter,
runs the same service/pipeline and renders the returned RunResult. Opening the
window performs no network request and does not require a key. The API key can
be kept in memory or, if the student opts in, protected by the Windows DPAPI
store; it is never written in plaintext.

The visual layer lives in :mod:`src.ui_theme` (identity, surfaces, rich text)
and :mod:`src.ui_charts` (Canvas charts computed from the real RunResult).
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
from src.identifiers import split_reference_ids
from src.local_explore import LOCAL_LABEL, export_markdown
from src.operation import AdmissionError, Ledger, LedgerError, OperationError, SessionConfig
from src.request_adapter import RequestValidationError, build_request
from src.run_service import PersistenceError, execute_local, execute_request
from src.ui_charts import CoverageBar, ScoreBarChart
from src.ui_theme import (
    FONT_BODY,
    FONT_BOLD,
    FONT_BRAND,
    FONT_H1,
    FONT_H2,
    FONT_SMALL,
    FONT_SMALL_BOLD,
    FONT_TITLE,
    UI_ACCENT,
    UI_BG,
    UI_BORDER,
    UI_DANGER,
    UI_DANGER_SOFT,
    UI_INFO,
    UI_INFO_SOFT,
    UI_NEUTRAL_SOFT,
    UI_SUCCESS,
    UI_SUCCESS_SOFT,
    UI_SURFACE,
    UI_SURFACE_ALT,
    UI_TEXT,
    UI_TEXT_FAINT,
    UI_TEXT_MUTED,
    UI_WARNING,
    UI_WARNING_SOFT,
    badge,
    configure_styles,
    divider,
    label,
    metric_card,
    rich_text,
    scrollable,
    section_header,
    status_kind,
    surface,
)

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
    "validation_revise": "La validación encontró riesgos que requieren ajustes.",
    "validation_insufficient": "La evidencia no alcanza para sostener la propuesta.",
    "insufficient_evidence_and_no_draft": "No hay evidencia suficiente ni propuesta completa.",
}
FINDING_ES = {
    "DATA_AVAILABILITY_RISK": (
        "Los datos públicos podrían no contener las variables necesarias.",
        "Verificar disponibilidad y granularidad antes de modelar; definir una contingencia concreta.",
    ),
    "METHOD_ALIGNMENT_WARNING": (
        "La metodología se apoya en un dominio distinto.",
        "Justificar la adaptación y mapear las variables del dominio de origen al académico.",
    ),
    "METHODOLOGICAL_ALIGNMENT": (
        "La metodología se apoya en un dominio distinto.",
        "Justificar la adaptación y mapear las variables del dominio de origen al académico.",
    ),
    "PLAN_FEASIBILITY": (
        "El cronograma puede ser optimista frente a la calidad de los datos.",
        "Añadir holgura y un plan de contingencia para la preparación de datos.",
    ),
    "METHODOLOGICAL_TRANSFER_GAP": (
        "La transferencia metodológica no está detallada.",
        "Definir transformaciones, supuestos y límites de la adaptación.",
    ),
    "TIMELINE_FEASIBILITY": (
        "El cronograma es optimista frente a la incertidumbre.",
        "Añadir holgura y hitos de verificación de datos.",
    ),
    "CONTINGENCY_VAGUENESS": (
        "El plan de contingencia es genérico.",
        "Definir criterios y umbrales para cambiar de estrategia.",
    ),
    "REFERENCE_CONSISTENCY_INFO": (
        "Una referencia no coincide del todo con el enfoque propuesto.",
        "Aclarar su uso conceptual o sustituirla por una fuente más cercana.",
    ),
    "EVIDENCE_CONTENT_MISSING": (
        "Ningún documento recuperado tiene resumen inspeccionable.",
        "Verificar el contenido antes de atribuir métodos o conclusiones; condicionar la propuesta.",
    ),
    "EVIDENCE_CONTENT_PARTIAL": (
        "Solo parte de los documentos tiene resumen.",
        "No atribuir métodos o conclusiones a documentos sin contenido inspeccionado.",
    ),
    "CONSTRAINT_CONFLICT": (
        "El formulario y el texto declaran restricciones distintas.",
        "Confirmar el valor correcto antes de continuar.",
    ),
    "LINE_ID_AS_REFERENCE": (
        "Se usó un ID de línea de investigación como referencia bibliográfica.",
        "Moverlo a líneas de investigación y citar solo document_id en las referencias.",
    ),
    "LINE_ID_UNKNOWN": (
        "Un ID de línea no existe en el inventario autorizado.",
        "Verificar el ID o eliminarlo; no es una cita bibliográfica.",
    ),
    "SEMANTIC_REVIEW_PENDING": (
        "La auditoría semántica final no se completó.",
        "Revisar los hallazgos semánticos iniciales pendientes; no asumir que se resolvieron.",
    ),
}
DETERMINISTIC_CODES = frozenset({
    "EMPTY_EVIDENCE", "MISSING_REQUIRED_FIELD", "MISSING_ADVISOR_DISCLAIMER",
    "REF_UNKNOWN", "REFERENCE_CONSISTENCY", "PLAN_OUT_OF_RANGE",
    "DATA_ACCESS_UNKNOWN", "DATA_ACCESS_PRIVATE", "BUDGET_PAID_RESOURCE",
    "HARDWARE_CONSTRAINT", "NON_ML_CONSTRAINT", "METRIC_AMBIGUOUS",
    "CONSTRAINT_CONFLICT", "EVIDENCE_CONTENT_MISSING", "EVIDENCE_CONTENT_PARTIAL",
})


def markdown_parts(text: str) -> list[tuple[str, str]]:
    """Render a small, safe Markdown subset into tagged Text parts."""
    parts: list[tuple[str, str]] = []
    for raw in str(text or "").splitlines():
        line = raw.rstrip()
        if not line.strip():
            parts.append(("\n", "body"))
            continue
        if line.startswith("### "):
            parts.append((line[4:].strip() + "\n", "h3"))
        elif line.startswith("## "):
            parts.append((line[3:].strip() + "\n", "h2"))
        elif line.startswith("# "):
            parts.append((line[2:].strip() + "\n", "h1"))
        elif line.lstrip().startswith("- "):
            depth = len(line) - len(line.lstrip())
            parts.append(("  " * (depth // 2) + "• " + line.lstrip()[2:].strip() + "\n", "bullet"))
        elif line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells and all(set(cell) <= set("-: ") for cell in cells):
                continue
            parts.append(("   ".join(cells) + "\n", "mono"))
        else:
            parts.append((line.replace("**", "").replace("`", "") + "\n", "body"))
    return parts


def finding_source(finding: dict) -> str:
    source = finding.get("source") if isinstance(finding, dict) else None
    if source in {"deterministic", "semantic"}:
        return source
    code = str((finding or {}).get("code") or "")
    return "deterministic" if code in DETERMINISTIC_CODES else "semantic"


def finding_text_es(finding: dict) -> tuple[str, str, str]:
    """Return (problema, acción, detalle original) in Spanish when known."""
    code = str(finding.get("code") or "")
    problem, action = FINDING_ES.get(
        code,
        ("Hallazgo de la revisión.", "Revisar el detalle y corregir antes de continuar."),
    )
    detail = str(finding.get("message") or "").strip()
    if finding.get("action"):
        detail += f" Acción original: {finding.get('action')}"
    return problem, action, detail
STAGE_LABELS = {
    "task_specification": "Entendiendo tu idea",
    "grounding_preventive": "Revisando restricciones",
    "evidence_retrieval": "Buscando antecedentes",
    "camel_dialogue": "Elaborando la propuesta",
    "tool_dispatch": "Usando herramientas autorizadas",
    "validation_initial": "Validando la propuesta",
    "validation_final": "Revisando la validación",
    "grounding_corrective": "Ajustando la propuesta",
    "report_generation": "Redactando el informe",
    "final_control": "Verificando el informe",
    "pipeline": "Finalizando",
    "provider_request": "Consultando al proveedor",
}
STAGE_CHIPS = (
    ("task_specification", "Idea"),
    ("evidence_retrieval", "Evidencia"),
    ("camel_dialogue", "Propuesta"),
    ("validation_initial", "Validación"),
    ("report_generation", "Informe"),
    ("final_control", "Control"),
)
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


def _stringify(value) -> str:
    if value is None or value == "" or value == [] or value == {}:
        return "—"
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value)
    if isinstance(value, dict):
        return ", ".join(f"{key}: {val}" for key, val in value.items())
    return str(value)


class App:
    """Single-window application; requires an existing Tk root."""

    def __init__(self, root, *, results_root: Path | str | None = None, ledger: Ledger | None = None,
                 session_path: Path | str | None = None):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.style = configure_styles(root)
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
        self.metric_values: dict[str, object] = {}
        self.stage_chips: dict[str, tuple] = {}

        root.title("ThesisAgent AI · Propuestas de tesis con evidencia")
        root.geometry("1240x750+20+40")
        root.minsize(1000, 680)
        root.configure(bg=UI_BG)
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build()
        self._load_saved_session()

    # ---------------------------------------------------------------- session state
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
            self._set_status("Sesión viva lista · clave protegida por el sistema", "success")
        elif self.session:
            self._set_status("Configuración recordada · falta la clave", "warning")
        elif error == "store_corrupt":
            self._set_status("Configuración guardada ilegible · modo local", "danger")
        else:
            self._set_status("Sesión: modo local", "neutral")

    def _set_status(self, text: str, kind: str = "neutral") -> None:
        self.status.configure(text=text)
        _, soft = {
            "success": (UI_SUCCESS, UI_SUCCESS_SOFT),
            "warning": (UI_WARNING, UI_WARNING_SOFT),
            "danger": (UI_DANGER, UI_DANGER_SOFT),
            "info": (UI_INFO, UI_INFO_SOFT),
            "neutral": (UI_TEXT_MUTED, UI_NEUTRAL_SOFT),
        }.get(kind, (UI_TEXT_MUTED, UI_NEUTRAL_SOFT))
        self.status.configure(bg=soft)

    # ---------------------------------------------------------------- layout
    def _build(self) -> None:
        tk = self.tk
        outer = tk.Frame(self.root, bg=UI_BG, bd=0)
        outer.pack(fill="both", expand=True)
        self._build_header(outer)

        body = tk.Frame(outer, bg=UI_BG, bd=0)
        body.pack(fill="both", expand=True, padx=20, pady=(4, 18))
        body.columnconfigure(0, weight=0, minsize=340)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self._build_sidebar(body)
        self._build_workspace(body)

    def _build_header(self, parent) -> None:
        tk, ttk = self.tk, self.ttk
        header = tk.Frame(parent, bg=UI_SURFACE, bd=0, highlightbackground=UI_BORDER,
                          highlightthickness=0, height=72)
        header.pack(fill="x")
        header.pack_propagate(False)
        inner = tk.Frame(header, bg=UI_SURFACE, bd=0)
        inner.pack(fill="both", expand=True, padx=20)

        mark = tk.Canvas(inner, width=40, height=40, bg=UI_ACCENT, highlightthickness=0, bd=0)
        mark.create_text(20, 20, text="TA", fill="#FFFFFF", font=(FONT_BRAND[0], 14, "bold"))
        mark.pack(side="left", pady=16)
        brand = tk.Frame(inner, bg=UI_SURFACE)
        brand.pack(side="left", padx=12)
        label(brand, "ThesisAgent AI", font=FONT_BRAND, bg=UI_SURFACE).pack(anchor="w")
        label(brand, "Propuestas de tesis con evidencia documental", font=FONT_SMALL,
              fg=UI_TEXT_MUTED, bg=UI_SURFACE).pack(anchor="w")

        right = tk.Frame(inner, bg=UI_SURFACE)
        right.pack(side="right")
        self.status = tk.Label(right, text="Sesión: modo local", font=FONT_SMALL_BOLD,
                               fg=UI_TEXT_MUTED, bg=UI_NEUTRAL_SOFT, padx=12, pady=6)
        self.status.pack(side="left", padx=(0, 10))
        ttk.Button(right, text="Configuración", command=self._open_config,
                   style="TButton").pack(side="left")

    def _build_sidebar(self, parent) -> None:
        tk, ttk = self.tk, self.ttk
        rail_holder = tk.Frame(parent, bg=UI_BG, bd=0)
        rail_holder.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        _canvas, rail = scrollable(rail_holder, bg=UI_BG)

        form_card = surface(rail, padding=18)
        form_card.pack(fill="x")
        inner = form_card.inner
        section_header(
            inner, "1 · Describe tu idea",
            "Escribe en lenguaje natural qué te gustaría investigar.",
        ).pack(fill="x")
        self.query = tk.Text(
            inner, height=6, width=1, wrap="word", undo=True, bd=0, relief="flat",
            bg=UI_SURFACE, fg=UI_TEXT, font=FONT_BODY, padx=10, pady=8,
            highlightthickness=1, highlightbackground=UI_BORDER,
            highlightcolor=UI_ACCENT, insertbackground=UI_ACCENT,
        )
        self.query.pack(fill="x", pady=(10, 4))
        label(inner, "Solo la consulta es obligatoria. El resto es opcional.",
              font=FONT_SMALL, fg=UI_TEXT_FAINT).pack(anchor="w")

        self._build_context(inner)

        self.live_button = ttk.Button(
            inner, text="Analizar mi idea", command=self._start_live, style="Primary.TButton"
        )
        self.live_button.pack(fill="x", pady=(16, 6))
        self.local_button = ttk.Button(
            inner, text="Explorar antecedentes documentales", command=self._start_local,
            style="Secondary.TButton",
        )
        self.local_button.pack(fill="x")
        label(inner, "La exploración no usa IA generativa ni consume cuota.",
              font=FONT_SMALL, fg=UI_TEXT_FAINT).pack(anchor="w", pady=(8, 0))

        corpus = surface(rail, padding=16)
        corpus.pack(fill="x", pady=(14, 0))
        c = corpus.inner
        label(c, "Colección documental", font=FONT_TITLE).pack(anchor="w")
        label(c, "119 documentos · snapshot 2026-11-30", font=FONT_SMALL_BOLD,
              fg=UI_ACCENT).pack(anchor="w", pady=(4, 2))
        label(c, "OpenAlex y ALICIA/UNI · búsqueda léxica TF-IDF, sin internet en vivo.",
              font=FONT_SMALL, fg=UI_TEXT_MUTED, wraplength=300, justify="left").pack(anchor="w")
        ttk.Button(c, text="Ver alcance de la colección", command=self._show_corpus_info,
                   style="Ghost.TButton").pack(anchor="w", pady=(8, 0))

    def _build_context(self, parent) -> None:
        tk, ttk = self.tk, self.ttk
        self.advanced_visible = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            parent, text="Añadir contexto opcional", variable=self.advanced_visible,
            command=self._toggle_advanced, style="Card.TCheckbutton",
        ).pack(anchor="w", pady=(10, 0))

        self.advanced = tk.Frame(parent, bg=UI_SURFACE, bd=0)
        grid = tk.Frame(self.advanced, bg=UI_SURFACE)
        grid.pack(fill="x", pady=(8, 0))
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)

        def cell(row: int, col: int, text: str) -> None:
            label(grid, text, font=FONT_SMALL, fg=UI_TEXT_MUTED).grid(
                row=row, column=col, sticky="w", pady=(6, 2))

        cell(0, 0, "Carrera / área")
        self.career = ttk.Combobox(grid, values=CAREER_SUGGESTIONS, width=22)
        self.career.grid(row=1, column=0, columnspan=2, sticky="we", padx=(0, 10))
        cell(0, 2, "Plazo (meses)")
        self.months = ttk.Entry(grid, width=10)
        self.months.grid(row=1, column=2, sticky="w", padx=(0, 10))
        cell(0, 3, "Presupuesto S/")
        self.budget = ttk.Entry(grid, width=12)
        self.budget.grid(row=1, column=3, sticky="w")

        cell(2, 0, "Acceso a datos")
        self.data_access = ttk.Combobox(grid, values=DATA_ACCESS_OPTIONS, width=22)
        self.data_access.grid(row=3, column=0, columnspan=2, sticky="we", padx=(0, 10))
        cell(2, 2, "Fuente o restricción")
        self.detail = ttk.Entry(grid, width=24)
        self.detail.grid(row=3, column=2, columnspan=2, sticky="we")

        cell(4, 0, "Habilidades (separadas por coma)")
        self.skills = ttk.Entry(grid, width=40)
        self.skills.grid(row=5, column=0, columnspan=4, sticky="we")
        cell(6, 0, "Hardware declarado")
        self.hardware = ttk.Entry(grid, width=40)
        self.hardware.grid(row=7, column=0, columnspan=4, sticky="we")

        checks = tk.Frame(self.advanced, bg=UI_SURFACE)
        checks.pack(fill="x", pady=(8, 0))
        self.check_public = tk.BooleanVar(value=False)
        self.check_no_gpu = tk.BooleanVar(value=False)
        ttk.Checkbutton(checks, text="Solo datos públicos", variable=self.check_public,
                        style="Card.TCheckbutton").pack(side="left")
        ttk.Checkbutton(checks, text="Sin GPU dedicada", variable=self.check_no_gpu,
                        style="Card.TCheckbutton").pack(side="left", padx=(16, 0))

    def _toggle_advanced(self) -> None:
        if self.advanced_visible.get():
            self.advanced.pack(fill="x")
        else:
            self.advanced.pack_forget()

    def _build_workspace(self, parent) -> None:
        tk, ttk = self.tk, self.ttk
        workspace = tk.Frame(parent, bg=UI_BG, bd=0)
        workspace.grid(row=0, column=1, sticky="nsew")

        header = tk.Frame(workspace, bg=UI_BG)
        header.pack(fill="x")
        titles = tk.Frame(header, bg=UI_BG)
        titles.pack(anchor="w")
        self.result_banner = label(titles, "Tu espacio de trabajo", font=FONT_H1, bg=UI_BG)
        self.result_banner.pack(anchor="w")
        self.result_pill = badge(titles, "Sin ejecución", "neutral", bg=UI_BG)
        self.result_pill.pack(anchor="w", pady=(4, 0))
        self.result_detail = label(
            titles,
            "Escribe tu idea y pulsa «Analizar mi idea», o explora antecedentes sin IA.",
            font=FONT_SMALL, fg=UI_TEXT_MUTED, bg=UI_BG, wraplength=640, justify="left",
        )
        self.result_detail.pack(anchor="w", pady=(4, 0))

        actions = tk.Frame(header, bg=UI_BG)
        actions.pack(anchor="w", pady=(8, 0))
        self.export_button = ttk.Button(actions, text="Exportar", command=self._export,
                                        style="Secondary.TButton")
        self.export_button.pack(side="left")
        self.folder_button = ttk.Button(actions, text="Abrir carpeta", command=self._open_folder,
                                        style="TButton")
        self.folder_button.pack(side="left", padx=8)
        self.retry_button = ttk.Button(actions, text="Reintentar",
                                       command=self._retry_with_answers, style="TButton")
        self.retry_button.pack(side="left", padx=(0, 8))
        self.retry_button.state(["disabled"])
        self.new_button = ttk.Button(actions, text="Nueva", command=self._new_investigation,
                                     style="Ghost.TButton")
        self.new_button.pack(side="left")

        self._build_stage_strip(workspace)

        self.result_notebook = ttk.Notebook(workspace)
        self.result_notebook.pack(fill="both", expand=True, pady=(12, 0))
        self._build_summary_tab()
        self._build_proposal_tab()
        self._build_evidence_tab()
        self._build_validation_tab()
        self._build_interpretation_tab()
        self._build_report_tab()
        self._build_activity_tab()
        self._set_running(False)

    def _build_stage_strip(self, parent) -> None:
        tk, ttk = self.tk, self.ttk
        strip = surface(parent, padding=12)
        strip.pack(fill="x", pady=(14, 0))
        inner = strip.inner
        row = tk.Frame(inner, bg=UI_SURFACE)
        row.pack(fill="x")
        for key, short in STAGE_CHIPS:
            chip = tk.Frame(row, bg=UI_SURFACE)
            chip.pack(side="left", padx=(0, 18))
            dot = tk.Label(chip, text="●", fg=UI_BORDER, bg=UI_SURFACE, font=(FONT_SMALL[0], 11))
            dot.pack(side="left")
            text = label(chip, short, font=FONT_SMALL, fg=UI_TEXT_FAINT, bg=UI_SURFACE)
            text.pack(side="left", padx=(4, 0))
            self.stage_chips[key] = (dot, text)
        self.progress = ttk.Progressbar(inner, mode="indeterminate", style="Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(10, 0))

    def _build_summary_tab(self) -> None:
        tk = self.tk
        tab = tk.Frame(self.result_notebook, bg=UI_SURFACE)
        self.result_notebook.add(tab, text="Resumen")
        self.summary_tab = tab
        _canvas, scroll = scrollable(tab, bg=UI_SURFACE)

        self.empty_state = tk.Frame(scroll, bg=UI_SURFACE)
        box = tk.Frame(self.empty_state, bg=UI_SURFACE, padx=28, pady=28)
        box.pack(anchor="nw")
        label(box, "Empieza con una idea de investigación", font=FONT_H1, bg=UI_SURFACE).pack(anchor="w")
        label(box, "ThesisAgent AI la convierte en una propuesta preliminar con evidencia del corpus.",
              font=FONT_BODY, fg=UI_TEXT_MUTED, bg=UI_SURFACE, wraplength=560,
              justify="left").pack(anchor="w", pady=(6, 14))
        for title, detail in (
            ("1. Configura una vez", "Clave, Free Tier y consentimiento. No se piden RPM, TPM ni márgenes."),
            ("2. Analiza tu idea", "Recibes propuesta, evidencia, validación y limitaciones reales."),
            ("3. Revisa y exporta", "Todo queda en una carpeta; puedes lanzar otra investigación sin reconfigurar."),
        ):
            card = surface(box, padding=12)
            card.pack(fill="x", pady=4)
            label(card.inner, title, font=FONT_SMALL_BOLD, fg=UI_ACCENT).pack(anchor="w")
            label(card.inner, detail, font=FONT_SMALL, fg=UI_TEXT_MUTED,
                  wraplength=560, justify="left").pack(anchor="w", pady=(2, 0))

        self.processing_state = tk.Frame(scroll, bg=UI_SURFACE)
        proc = tk.Frame(self.processing_state, bg=UI_SURFACE, padx=28, pady=48)
        proc.pack(anchor="nw")
        label(proc, "Trabajando en tu investigación…", font=FONT_H1, bg=UI_SURFACE).pack(anchor="w")
        label(proc, "Verás aquí el avance real del sistema y, al terminar, los resultados.",
              font=FONT_BODY, fg=UI_TEXT_MUTED, bg=UI_SURFACE).pack(anchor="w", pady=(6, 0))

        self.results_body = tk.Frame(scroll, bg=UI_SURFACE)
        hero = surface(self.results_body, padding=18)
        self.hero_title = label(hero.inner, "Resultado", font=FONT_H2)
        self.hero_title.pack(anchor="w")
        self.hero_detail = label(hero.inner, "", font=FONT_SMALL, fg=UI_TEXT_MUTED,
                                  wraplength=600, justify="left")
        self.hero_detail.pack(anchor="w", pady=(4, 0))

        proposal = surface(self.results_body, padding=18)
        proposal.pack(fill="x", pady=(14, 0))
        section_header(proposal.inner, "Propuesta y viabilidad",
                       "Lo que se obtuvo, su estado y lo que falta confirmar.").pack(fill="x")
        self.summary_proposal_title = label(
            proposal.inner, "—", font=FONT_H2, bg=UI_SURFACE, wraplength=600, justify="left"
        )
        self.summary_proposal_title.pack(anchor="w", pady=(8, 2))
        self.summary_viability = label(proposal.inner, "—", font=FONT_BOLD, bg=UI_SURFACE)
        self.summary_viability.pack(anchor="w", pady=(4, 2))
        self.summary_viability_detail = label(
            proposal.inner, "", font=FONT_SMALL, fg=UI_TEXT_MUTED, bg=UI_SURFACE,
            wraplength=600, justify="left",
        )
        self.summary_viability_detail.pack(anchor="w")

        risks = surface(self.results_body, padding=18)
        risks.pack(fill="x", pady=(14, 0))
        section_header(risks.inner, "Riesgos y validación",
                       "Hallazgos que condicionan la propuesta.").pack(fill="x")
        self.risks_text = rich_text(risks.inner, height=6, bg=UI_SURFACE)

        actions = surface(self.results_body, padding=18)
        actions.pack(fill="x", pady=(14, 0))
        section_header(actions.inner, "Siguientes acciones",
                       "Qué revisar o aportar antes de continuar.").pack(fill="x")
        self.actions_text = rich_text(actions.inner, height=5, bg=UI_SURFACE)

        evidence_card = surface(self.results_body, padding=18)
        evidence_card.pack(fill="x", pady=(14, 0))
        section_header(evidence_card.inner, "Evidencia y contenido",
                       "La coincidencia léxica no es verificación científica.").pack(fill="x")
        self.evidence_summary = label(
            evidence_card.inner, "—", font=FONT_SMALL, fg=UI_TEXT_MUTED, bg=UI_SURFACE,
            wraplength=600, justify="left",
        )
        self.evidence_summary.pack(anchor="w", pady=(6, 0))

        continuation = surface(self.results_body, padding=18)
        continuation.pack(fill="x", pady=(14, 0))
        section_header(continuation.inner, "Cómo continuar",
                       "Una nueva ejecución requiere datos o precisiones nuevas.").pack(fill="x")
        self.continuation_text = label(
            continuation.inner, "—", font=FONT_SMALL, fg=UI_TEXT_MUTED, bg=UI_SURFACE,
            wraplength=600, justify="left",
        )
        self.continuation_text.pack(anchor="w", pady=(6, 0))

        corpus = surface(self.results_body, padding=18)
        corpus.pack(fill="x", pady=(14, 0))
        section_header(corpus.inner, "Cobertura documental",
                       "Similitud léxica del corpus, no probabilidad ni calidad científica.").pack(fill="x")
        self.coverage = CoverageBar(corpus.inner, bg=UI_SURFACE)
        self.coverage.pack(fill="x", pady=(8, 0))

        limits = surface(self.results_body, padding=18)
        limits.pack(fill="x", pady=(14, 0))
        section_header(limits.inner, "Limitaciones de esta ejecución",
                       "Lo que el sistema no puede garantizar.").pack(fill="x")
        self.limits_holder = tk.Frame(limits.inner, bg=UI_SURFACE)
        self.limits_holder.pack(fill="x", pady=(8, 0))

        storage = surface(self.results_body, padding=18)
        storage.pack(fill="x", pady=(14, 0))
        section_header(storage.inner, "Trazabilidad", "Dónde quedó guardada la ejecución.").pack(fill="x")
        self.storage_text = label(storage.inner, "Aún no hay resultados guardados.",
                                   font=FONT_SMALL, fg=UI_TEXT_MUTED, wraplength=600, justify="left")
        self.storage_text.pack(anchor="w", pady=(6, 0))

        self.summary_text = rich_text(self.results_body, height=8, bg=UI_SURFACE)
        self._show_state("empty")

    def _build_proposal_tab(self) -> None:
        tk, ttk = self.tk, self.ttk
        tab = tk.Frame(self.result_notebook, bg=UI_SURFACE)
        self.result_notebook.add(tab, text="Propuesta")
        _canvas, scroll = scrollable(tab, bg=UI_SURFACE)

        holder = surface(scroll, padding=18)
        holder.pack(fill="x", pady=(0, 10))
        section_header(holder.inner, "Propuesta preliminar",
                       "Borrador asistido; requiere revisión académica humana.").pack(fill="x")
        self.proposal_title_label = label(
            holder.inner, "—", font=FONT_H2, bg=UI_SURFACE, wraplength=560, justify="left"
        )
        self.proposal_title_label.pack(anchor="w", pady=(8, 0))
        self.proposal_fields = tk.Frame(holder.inner, bg=UI_SURFACE)
        self.proposal_fields.pack(fill="x", pady=(8, 0))

        plan_card = surface(scroll, padding=18)
        plan_card.pack(fill="x", pady=(0, 10))
        section_header(plan_card.inner, "Cronograma",
                       "Hitos semanales declarados por la propuesta.").pack(fill="x")
        self.plan_tree = ttk.Treeview(plan_card.inner, columns=("activity", "start", "end"),
                                      show="headings", height=5)
        for column, heading, width in (("activity", "Actividad", 420),
                                       ("start", "Inicio (sem)", 90),
                                       ("end", "Fin (sem)", 90)):
            self.plan_tree.heading(column, text=heading)
            self.plan_tree.column(column, width=width, anchor="w")
        self.plan_tree.pack(fill="x", pady=(8, 0))

        refs_card = surface(scroll, padding=18)
        refs_card.pack(fill="x", pady=(0, 10))
        section_header(refs_card.inner, "Referencias del corpus",
                       "Metadatos del EvidencePack; el contenido solo se inspecciona si hay resumen.").pack(fill="x")
        self.references_tree = ttk.Treeview(
            refs_card.inner,
            columns=("id", "title", "authors", "year", "url", "content"),
            show="headings", height=5,
        )
        for column, heading, width in (
            ("id", "ID", 120), ("title", "Título", 280), ("authors", "Autores", 170),
            ("year", "Año", 55), ("url", "Enlace", 170), ("content", "Resumen", 80),
        ):
            self.references_tree.heading(column, text=heading)
            self.references_tree.column(column, width=width, anchor="w")
        self.references_tree.pack(fill="x", pady=(8, 0))
        self.references_tree.bind("<Double-1>", self._open_reference_link)
        self.research_line_refs = label(
            refs_card.inner, "Sin líneas de investigación citadas.", font=FONT_SMALL,
            fg=UI_TEXT_MUTED, bg=UI_SURFACE, wraplength=620, justify="left",
        )
        self.research_line_refs.pack(anchor="w", pady=(6, 0))

        alt_card = surface(scroll, padding=18)
        alt_card.pack(fill="x", pady=(0, 10))
        section_header(alt_card.inner, "Alternativas generadas",
                       "Razones, supuestos y limitaciones declaradas.").pack(fill="x")
        self.alternatives_holder = tk.Frame(alt_card.inner, bg=UI_SURFACE)
        self.alternatives_holder.pack(fill="x", pady=(8, 0))

        detail = surface(scroll, padding=18)
        detail.pack(fill="x", pady=(0, 10))
        section_header(detail.inner, "Detalle completo",
                       "Texto íntegro de la propuesta para revisión y exportación.").pack(fill="x")
        self.proposal_text = rich_text(detail.inner, height=16, bg=UI_SURFACE)

    def _build_evidence_tab(self) -> None:
        tk, ttk = self.tk, self.ttk
        tab = tk.Frame(self.result_notebook, bg=UI_SURFACE)
        self.result_notebook.add(tab, text="Evidencia")
        _canvas, scroll = scrollable(tab, bg=UI_SURFACE)
        holder = surface(scroll, padding=18)
        holder.pack(fill="x", pady=(0, 10))
        section_header(holder.inner, "Antecedentes documentales",
                       "Orden léxico por similitud TF-IDF; no mide pertinencia ni calidad.").pack(fill="x")
        self.chart = ScoreBarChart(holder.inner, bg=UI_SURFACE, height=236)
        self.chart.pack(fill="x", pady=(10, 0))

        table = tk.Frame(holder.inner, bg=UI_SURFACE)
        table.pack(fill="both", expand=True, pady=(10, 0))
        columns = ("id", "title", "year", "score", "url")
        self.evidence_tree = ttk.Treeview(table, columns=columns, show="headings", height=8)
        for column, heading, width in (
            ("id", "ID", 80), ("title", "Título", 300), ("year", "Año", 50),
            ("score", "Score léxico (no probabilidad)", 130), ("url", "URL", 160),
        ):
            self.evidence_tree.heading(column, text=heading)
            self.evidence_tree.column(column, width=width, anchor="w")
        self.evidence_tree.pack(fill="both", expand=True)
        self.evidence_tree.bind("<Double-1>", self._open_selected_link)
        self.evidence_stats = label(holder.inner, "", font=FONT_SMALL, fg=UI_TEXT_MUTED,
                                     wraplength=600, justify="left")
        self.evidence_stats.pack(anchor="w", pady=(6, 0))
        self.lines_text = rich_text(holder.inner, height=5, bg=UI_SURFACE)

    def _build_validation_tab(self) -> None:
        tk = self.tk
        tab = tk.Frame(self.result_notebook, bg=UI_SURFACE)
        self.result_notebook.add(tab, text="Validación")
        holder = surface(tab, padding=18)
        holder.pack(fill="both", expand=True)
        section_header(holder.inner, "Validación de la propuesta",
                       "Controles por reglas y auditoría semántica; no sustituye la revisión humana.").pack(fill="x")
        self.validation_text = rich_text(holder.inner, height=16, bg=UI_SURFACE)

    def _build_interpretation_tab(self) -> None:
        tk = self.tk
        tab = tk.Frame(self.result_notebook, bg=UI_SURFACE)
        self.result_notebook.add(tab, text="Lectura")
        holder = surface(tab, padding=18)
        holder.pack(fill="both", expand=True)
        section_header(holder.inner, "Cómo se interpretó tu idea",
                       "Resumen del TaskSpec; no es una evaluación de tu persona.").pack(fill="x")
        self.task_text = rich_text(holder.inner, height=14, bg=UI_SURFACE)

    def _build_report_tab(self) -> None:
        tk = self.tk
        tab = tk.Frame(self.result_notebook, bg=UI_SURFACE)
        self.result_notebook.add(tab, text="Informe")
        holder = surface(tab, padding=18)
        holder.pack(fill="both", expand=True)
        section_header(holder.inner, "Informe exportable",
                       "Markdown generado por la ejecución; puedes exportarlo.").pack(fill="x")
        self.report_text = rich_text(holder.inner, height=18, bg=UI_SURFACE)

    def _build_activity_tab(self) -> None:
        tk = self.tk
        tab = tk.Frame(self.result_notebook, bg=UI_SURFACE)
        self.result_notebook.add(tab, text="Actividad")
        holder = surface(tab, padding=18)
        holder.pack(fill="both", expand=True)
        section_header(holder.inner, "Actividad real del sistema",
                       "Eventos del pipeline y uso registrado; detalle técnico secundario.").pack(fill="x")
        metrics = tk.Frame(holder.inner, bg=UI_SURFACE)
        metrics.pack(fill="x", pady=(10, 0))
        for index, (key, caption, hint) in enumerate((
            ("attempts", "Intentos de API", "de un máximo local de 18"),
            ("sessions", "Sesiones de diálogo", "máximo local 2"),
            ("tokens", "Tokens reportados", "solo si el proveedor los informa"),
            ("documents", "Documentos recuperados", "del corpus congelado"),
        )):
            row, column = divmod(index, 2)
            tile = metric_card(metrics, caption, "—", hint)
            tile.grid(row=row, column=column, sticky="nsew",
                      padx=(0 if column == 0 else 10, 0),
                      pady=(0 if row == 0 else 10, 0))
            metrics.columnconfigure(column, weight=1)
            self.metric_values[key] = tile.value_label
        divider(holder.inner, bg=UI_SURFACE)
        self.activity_text = rich_text(holder.inner, height=12, bg=UI_SURFACE)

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

    # -------------------------------------------------------------- state views
    def _show_state(self, state: str) -> None:
        for name, frame in (("empty", self.empty_state), ("processing", self.processing_state),
                            ("results", self.results_body)):
            if name == state:
                frame.pack(fill="both", expand=True, pady=(8, 0))
            else:
                frame.pack_forget()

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
        window.configure(bg=UI_BG)
        window.minsize(580, 560)
        try:
            window.attributes("-alpha", 1.0)
        except tk.TclError:
            pass
        outer = tk.Frame(window, bg=UI_BG, padx=18, pady=18)
        outer.pack(fill="both", expand=True)

        card = surface(outer, padding=20)
        card.pack(fill="both", expand=True)
        inner = card.inner
        section_header(
            inner, "Configura tu sesión una sola vez",
            "ThesisAgent AI gestiona los límites internamente; no necesitas RPM, TPM ni márgenes.",
        ).pack(fill="x")
        secure_ok = session_store.secure_store_available()
        stored = bool(self._api_key)
        info = tk.Frame(inner, bg=UI_SURFACE)
        info.pack(fill="x", pady=(10, 0))
        label(info, "Modelo ratificado", font=FONT_SMALL, fg=UI_TEXT_MUTED).pack(side="left")
        label(info, "gemini-3.1-flash-lite", font=FONT_SMALL_BOLD, fg=UI_TEXT).pack(side="left", padx=(8, 0))
        badge(info, "Solo lectura", "neutral", bg=UI_SURFACE).pack(side="left", padx=(12, 0))
        badge(info, "DPAPI disponible" if secure_ok else "Solo memoria", 
              "success" if secure_ok else "warning", bg=UI_SURFACE).pack(side="right")

        label(inner, "Clave de API (enmascarada)", font=FONT_SMALL_BOLD,
              fg=UI_TEXT_MUTED).pack(anchor="w", pady=(14, 2))
        key_entry = ttk.Entry(inner, show="*", width=56)
        key_entry.pack(anchor="w")
        label(
            inner,
            ("Hay una clave guardada en este equipo. Escribe otra para reemplazarla."
             if stored else "La clave se mantiene en memoria salvo que elijas recordarla."),
            font=FONT_SMALL, fg=UI_TEXT_MUTED,
        ).pack(anchor="w", pady=(3, 0))

        free = tk.BooleanVar(value=bool(self.session and self.session.free_tier_confirmed))
        consent = tk.BooleanVar(value=bool(self.session and self.session.consent_accepted))
        ttk.Checkbutton(inner, text="Confirmo plan Free Tier sin facturación", variable=free,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(14, 2))
        ttk.Checkbutton(
            inner, text="Acepto enviar mi consulta a Google y no incluir datos sensibles",
            variable=consent, style="Card.TCheckbutton",
        ).pack(anchor="w")

        remember = tk.BooleanVar(value=stored and secure_ok)
        remember_box = ttk.Checkbutton(
            inner, text="Recordar la clave en este equipo (almacén seguro de Windows)",
            variable=remember, style="Card.TCheckbutton",
        )
        remember_box.pack(anchor="w", pady=(8, 0))
        if not secure_ok:
            remember_box.state(["disabled"])
            label(inner, "El almacén seguro no está disponible; la clave quedará solo en memoria.",
                  font=FONT_SMALL, fg=UI_WARNING).pack(anchor="w", pady=(2, 0))

        links = tk.Frame(inner, bg=UI_SURFACE)
        links.pack(anchor="w", pady=(10, 0))
        for text, url in AI_STUDIO_LINKS:
            link = label(links, text, font=FONT_SMALL_BOLD, fg=UI_ACCENT,
                         bg=UI_SURFACE, cursor="hand2")
            link.pack(side="left", padx=(0, 14))
            link.bind("<Button-1>", lambda _event, target=url: webbrowser.open(target))
        label(
            inner,
            "Puedes comprobar proyecto, plan y uso en AI Studio. La app no verifica la cuota real "
            "del proveedor ni guarda la clave en texto plano.",
            font=FONT_SMALL, fg=UI_TEXT_MUTED, wraplength=560, justify="left",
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
            config = {
                "model": session.model,
                "free_tier_confirmed": True,
                "consent_accepted": True,
                "confirmed_at": session.confirmed_at.isoformat(),
            }
            try:
                session_store.save(config, key=key, remember_key=bool(remember.get()),
                                   path=self.session_path)
            except session_store.SecureStoreUnavailable:
                session_store.save(config, key=None, remember_key=False, path=self.session_path)
                self._message(
                    "Clave solo en memoria",
                    "El almacén seguro no está disponible. La configuración se guardó, pero la clave "
                    "se usará solo en esta sesión.",
                )
            self._apply_session(values, key)
            key_entry.delete(0, "end")
            window.destroy()

        def delete_key() -> None:
            session_store.clear_key(self.session_path)
            self._set_status("Sesión viva lista · clave en memoria", "info")
            remember.set(False)
            self._message(
                "Clave eliminada",
                "La clave guardada en el sistema fue eliminada. La copia en memoria se conserva "
                "hasta cerrar la aplicación.",
            )

        def delete_all() -> None:
            session_store.delete(self.session_path)
            self.session = None
            self._api_key = None
            self._set_status("Sesión: modo local", "neutral")
            window.destroy()

        buttons = tk.Frame(inner, bg=UI_SURFACE)
        buttons.pack(fill="x", pady=(18, 0))
        ttk.Button(buttons, text="Guardar configuración", command=save,
                   style="Primary.TButton").pack(side="right")
        secondary = tk.Frame(inner, bg=UI_SURFACE)
        secondary.pack(fill="x", pady=(8, 0))
        ttk.Button(secondary, text="Eliminar clave guardada", command=delete_key,
                   style="TButton").pack(side="left")
        ttk.Button(secondary, text="Eliminar configuración", command=delete_all,
                   style="Ghost.TButton").pack(side="left", padx=8)

    def _apply_session(self, values: dict, key: str) -> None:
        """Validate confirmations, keep the key by reference and update the status line."""
        if not isinstance(key, str) or not key.strip():
            raise OperationError("missing_key")
        session = build_session(values)
        self.session = session
        self._api_key = key.strip()
        self._set_status("Sesión viva lista", "success")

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
        self._show_state("processing")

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
                    self._render_failure(name, detail)
                return
        except queue.Empty:
            pass
        if self._running:
            self.root.after(120, self._poll)

    def _render_failure(self, name: str, detail: str) -> None:
        self._show_state("results")
        friendly = self._friendly_error(name, detail)
        self.result_banner.configure(text="No se pudo completar")
        self.result_pill.configure(text="Error", bg=UI_DANGER_SOFT, fg=UI_DANGER)
        self.result_detail.configure(text=friendly)
        self.hero_title.configure(text="La ejecución no terminó")
        self.hero_detail.configure(text=friendly)
        self.summary_proposal_title.configure(text="Sin propuesta")
        self.summary_viability.configure(text="Error de ejecución")
        self.summary_viability_detail.configure(text=friendly)
        self._set_rich(self.risks_text, [("No se generaron resultados nuevos.\n", "danger")])
        self._set_rich(self.actions_text, [("Revisa el detalle y vuelve a intentarlo.\n", "muted")])
        self.evidence_summary.configure(text="Sin evidencia nueva.")
        self.continuation_text.configure(text="Puedes reintentar o seguir con la exploración local.")
        for value in self.metric_values.values():
            value.configure(text="—")
        self.chart.render([])
        self.coverage.render(None, None)
        for child in self.limits_holder.winfo_children():
            child.destroy()
        label(self.limits_holder, "No se generaron resultados nuevos; tus ejecuciones anteriores se conservan.",
              font=FONT_SMALL, fg=UI_TEXT_MUTED, wraplength=600, justify="left").pack(anchor="w")
        self.storage_text.configure(text="No se guardó una ejecución nueva.")
        self._set_rich(self.summary_text, [
            ("Puedes intentarlo de nuevo o seguir con la exploración local.\n", "body"),
            ("El detalle técnico quedó registrado en la pestaña Actividad.\n", "muted"),
        ])
        self._append_activity(
            {"stage": "diagnostic", "summary": f"Detalle técnico: {name}", "status": "error"}
        )
        self.result_detail.configure(text=friendly)
        self.retry_button.state(["disabled"])
        self.export_button.state(["disabled"])

    def _set_running(self, running: bool) -> None:
        self._running = running
        state = ["disabled"] if running else ["!disabled"]
        for button in (self.live_button, self.local_button):
            button.state(state)
        if running:
            self.export_button.state(["disabled"])
            try:
                self.progress.pack(fill="x", pady=(10, 0))
                self.progress.start(14)
            except Exception:  # noqa: BLE001
                pass
            for dot, text in self.stage_chips.values():
                dot.configure(fg=UI_BORDER)
                text.configure(fg=UI_TEXT_FAINT)
        else:
            try:
                self.progress.stop()
                self.progress.pack_forget()
            except Exception:  # noqa: BLE001
                pass
            if self._result:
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

    def _new_investigation(self) -> None:
        if self._running:
            return
        self._reset_result_view("Escribe una nueva idea para empezar otra investigación.")
        self._show_state("empty")
        self.result_banner.configure(text="Tu espacio de trabajo")
        self.result_pill.configure(text="Sin ejecución", bg=UI_NEUTRAL_SOFT, fg=UI_TEXT_MUTED)
        self.result_detail.configure(text="Describe tu idea y pulsa «Analizar mi idea».")
        self.query.delete("1.0", "end")
        self.query.focus_set()

    def _reset_result_view(self, initial_activity: str) -> None:
        self._result = None
        self._activity_events = []
        self.result_banner.configure(text="Analizando…")
        self.result_pill.configure(text="En curso", bg=UI_INFO_SOFT, fg=UI_INFO)
        self.result_detail.configure(text=initial_activity)
        for widget in (self.summary_text, self.task_text, self.proposal_text,
                       self.validation_text, self.report_text, self.activity_text):
            self._set_rich(widget, [])
        self._set_rich(self.lines_text, [])
        for item in self.evidence_tree.get_children():
            self.evidence_tree.delete(item)
        self.evidence_stats.configure(text="")
        self.chart.render([])
        self.coverage.render(None, None)
        for value in self.metric_values.values():
            value.configure(text="—")
        self.hero_title.configure(text="Resultado")
        self.hero_detail.configure(text="")
        self.summary_proposal_title.configure(text="—")
        self.summary_viability.configure(text="—")
        self.summary_viability_detail.configure(text="")
        self._set_rich(self.risks_text, [])
        self._set_rich(self.actions_text, [])
        self.evidence_summary.configure(text="—")
        self.continuation_text.configure(text="—")
        for child in self.limits_holder.winfo_children():
            child.destroy()
        self.storage_text.configure(text="Aún no hay resultados guardados.")
        self.retry_button.state(["disabled"])
        self.export_button.state(["disabled"])
        self._append_activity({"stage": "pipeline", "summary": initial_activity, "status": "running"})

    def retry_button_state(self, enabled: bool) -> None:  # pragma: no cover - compatibility shim
        if hasattr(self, "retry_button"):
            self.retry_button.state(["!disabled"] if enabled else ["disabled"])

    def _mark_stages_finished(self, result: dict) -> None:
        failed = {
            str(event.get("stage"))
            for event in self._activity_events
            if isinstance(event, dict) and str(event.get("status") or "").upper() in {"FAILED", "ERROR"}
        }
        warned = {
            str(event.get("stage"))
            for event in self._activity_events
            if isinstance(event, dict) and str(event.get("status") or "").upper() == "REVISE"
        }
        for key, (dot, text) in self.stage_chips.items():
            if key in failed:
                dot.configure(fg=UI_DANGER)
                text.configure(fg=UI_DANGER)
            elif key in warned:
                dot.configure(fg=UI_WARNING)
                text.configure(fg=UI_WARNING)
            else:
                dot.configure(fg=UI_SUCCESS)
                text.configure(fg=UI_SUCCESS)

    def _append_activity(self, event: dict) -> None:
        if not isinstance(event, dict):
            return
        self._activity_events.append(event)
        stage = str(event.get("stage") or "pipeline")
        summary = str(event.get("summary") or "")
        status = str(event.get("status") or "")
        friendly = STAGE_LABELS.get(stage, stage.replace("_", " ").capitalize())
        if stage in self.stage_chips:
            dot, text = self.stage_chips[stage]
            lowered = status.lower()
            if lowered in {"failed", "error"}:
                dot.configure(fg=UI_DANGER)
                text.configure(fg=UI_DANGER)
            elif lowered in {"completed", "success", "ok"}:
                dot.configure(fg=UI_SUCCESS)
                text.configure(fg=UI_SUCCESS)
            else:
                dot.configure(fg=UI_ACCENT)
                text.configure(fg=UI_ACCENT)
        self.result_detail.configure(text=f"{friendly}…")
        line = f"{friendly}: {summary}" + (f" [{status}]" if status else "")
        current = self.activity_text.get("1.0", "end").strip()
        text = f"{current}\n{line}" if current else line
        self._set_rich(self.activity_text, [(text, "body")])
        self.activity_text.see("end")

    # ---------------------------------------------------------------- render helpers
    def _set_rich(self, widget, parts) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        for text, tag in parts:
            widget.insert("end", text, tag)
        widget.configure(state="disabled")

    def _render(self, result: dict) -> None:
        self._show_state("results")
        status = result.get("status")
        mode = result.get("mode")
        if mode == "local_retrieval":
            kind = "info"
            self.result_banner.configure(text="Antecedentes documentales")
            self.result_pill.configure(text="Exploración local", bg=UI_INFO_SOFT, fg=UI_INFO)
            self.result_detail.configure(text=LOCAL_LABEL)
        else:
            kind = status_kind(status)
            self.result_banner.configure(text=STATUS_LABELS.get(status, "Resultado"))
            reason = result.get("close_reason") or (result.get("metrics") or {}).get("close_reason") or ""
            self.result_detail.configure(
                text=REASON_LABELS.get(reason, "Revisa el resumen y las limitaciones.")
            )
        self._render_summary(result)
        self._render_task(result)
        self._render_evidence(result)
        self._render_proposal(result)
        self._render_validation(result)
        self._render_report(result)
        self._render_activity(result)
        self._mark_stages_finished(result)
        needs_answers = status == "NEEDS_CLARIFICATION"
        validation = result.get("validation") or {}
        is_local = result.get("mode") == "local_retrieval"
        can_continue = (not is_local) and (
            needs_answers or status == "PARTIAL" or validation.get("status") == "REVISE"
        )
        self.retry_button.state(["!disabled"] if can_continue else ["disabled"])
        self.export_button.state(["!disabled"])
        if is_local:
            self.result_detail.configure(text=LOCAL_LABEL)
        elif needs_answers:
            self.result_detail.configure(
                text="Hay preguntas reales pendientes. Complétalas y pulsa «Reintentar»."
            )
        elif can_continue:
            self.result_detail.configure(
                text="Hay hallazgos abiertos. Revisa los riesgos y pulsa «Reintentar» para añadir precisiones."
            )
        self._apply_pill(status, mode)

    def _apply_pill(self, status, mode) -> None:
        if mode == "local_retrieval":
            self.result_pill.configure(text="Exploración local", bg=UI_INFO_SOFT, fg=UI_INFO)
            return
        kind = status_kind(status)
        text = {
            "success": "Aprobada",
            "warning": "Requiere ajustes",
            "danger": "Falló",
            "info": "Requiere tu respuesta",
        }.get(kind, "Resultado")
        bg, fg = {
            "success": (UI_SUCCESS_SOFT, UI_SUCCESS),
            "warning": (UI_WARNING_SOFT, UI_WARNING),
            "danger": (UI_DANGER_SOFT, UI_DANGER),
            "info": (UI_INFO_SOFT, UI_INFO),
            "neutral": (UI_NEUTRAL_SOFT, UI_TEXT_MUTED),
        }[kind]
        self.result_pill.configure(text=text, bg=bg, fg=fg)

    def _render_summary(self, result: dict) -> None:
        metrics = result.get("metrics") or {}
        evidence = result.get("evidence") or {}
        statistics = evidence.get("statistics") or result.get("statistics") or {}
        corpus = statistics.get("corpus") or {}
        topic = statistics.get("topic") or {}
        content = statistics.get("content") or {}
        documents = evidence.get("documents") or result.get("documents") or []
        status = result.get("status")
        validation = result.get("validation") or {}
        findings = [f for f in (validation.get("findings") or []) if isinstance(f, dict)]
        draft = result.get("draft") or {}
        selected = draft.get("selected") if isinstance(draft.get("selected"), dict) else None
        reason = REASON_LABELS.get(
            result.get("close_reason") or metrics.get("close_reason") or "",
            "Revisa las limitaciones.",
        )

        self.hero_title.configure(
            text="Antecedentes documentales" if result.get("mode") == "local_retrieval"
            else "Resumen de la ejecución"
        )
        self.hero_detail.configure(text=reason)

        if result.get("mode") == "local_retrieval":
            self.summary_proposal_title.configure(text="Exploración de antecedentes")
            self.summary_viability.configure(text="Sin propuesta generada")
            self.summary_viability_detail.configure(
                text="La exploración local recupera documentos y estadísticas; no genera ni valida una propuesta."
            )
        elif selected:
            self.summary_proposal_title.configure(text=str(selected.get("title") or "Propuesta sin título"))
            validation_status = validation.get("status") or status
            labels = {"PASS": "Aprobada por los controles", "REVISE": "Requiere ajustes",
                      "INSUFFICIENT": "Evidencia insuficiente"}
            self.summary_viability.configure(
                text=f"Viabilidad: {labels.get(validation_status, validation_status or 'sin dictamen')}"
            )
            critical = sum(1 for f in findings if f.get("severity") == "CRITICAL")
            warnings = sum(1 for f in findings if f.get("severity") == "WARNING")
            self.summary_viability_detail.configure(
                text=f"{critical} riesgo(s) crítico(s) y {warnings} advertencia(s). "
                     "La propuesta es preliminar y requiere revisión académica humana."
            )
        else:
            self.summary_proposal_title.configure(text="Sin propuesta completa")
            self.summary_viability.configure(text="No se seleccionó una propuesta")
            self.summary_viability_detail.configure(text=reason)

        risk_parts: list[tuple[str, str]] = []
        if findings:
            for finding in findings:
                problem, action, _detail = finding_text_es(finding)
                source = "Validación determinista" if finding_source(finding) == "deterministic" else "Auditoría semántica"
                tag = {"CRITICAL": "danger", "WARNING": "warning"}.get(finding.get("severity"), "body")
                risk_parts.append((f"[{finding.get('severity')}] {problem}\n", tag))
                if finding.get("pending"):
                    risk_parts.append(("  Pendiente de verificación: S2 no concluyó.\n", "warning"))
                risk_parts.append((f"  {source}. Acción: {action}\n", "muted"))
        else:
            risk_parts.append(("Sin hallazgos de validación reportados.\n", "muted"))
        self._set_rich(self.risks_text, risk_parts)

        actions: list[str] = []
        for finding in findings:
            _problem, action, _detail = finding_text_es(finding)
            if action not in actions:
                actions.append(action)
        if actions:
            self._set_rich(self.actions_text, [(f"• {action}\n", "bullet") for action in actions])
        else:
            self._set_rich(self.actions_text, [("No hay acciones pendientes reportadas.\n", "muted")])

        total_docs = content.get("documents", len(documents))
        with_abstract = content.get("with_abstract")
        if with_abstract is None:
            with_abstract = sum(
                1 for doc in documents
                if (isinstance(doc.get("abstract"), str) and doc["abstract"].strip())
                or doc.get("abstract_available") is True
            )
        matched = topic.get("matched_count")
        evidence_bits = [f"{total_docs} documento(s) recuperado(s) del corpus congelado"]
        if isinstance(with_abstract, int):
            evidence_bits.append(f"{with_abstract} con resumen inspeccionable")
            evidence_bits.append(f"{max(0, total_docs - with_abstract)} solo título/palabras clave")
        if isinstance(matched, int):
            evidence_bits.append(f"{matched} coincidencias léxicas en la colección")
        evidence_text = " · ".join(evidence_bits) + "."
        if isinstance(with_abstract, int) and total_docs and with_abstract == 0:
            evidence_text += " No se inspeccionó el contenido: la coincidencia léxica no verifica pertinencia ni calidad."
        self.evidence_summary.configure(text=evidence_text)

        if result.get("mode") == "local_retrieval":
            continuation = "Puedes exportar los antecedentes o iniciar una investigación con IA."
        elif status == "SUCCESS":
            continuation = "Puedes exportar el informe o iniciar otra investigación sin reconfigurar."
        elif status in {"PARTIAL", "NEEDS_CLARIFICATION"} or validation.get("status") == "REVISE":
            continuation = (
                "El resultado es parcial porque hay hallazgos abiertos. Revisa las acciones y pulsa "
                "«Reintentar» para añadir datos o precisiones; no se repetirá automáticamente."
            )
        else:
            continuation = "Revisa el diagnóstico en Actividad antes de decidir una nueva ejecución."
        self.continuation_text.configure(text=continuation)

        self.metric_values["attempts"].configure(
            text=str(metrics.get("llm_calls", "—")) if metrics else "—")
        self.metric_values["sessions"].configure(
            text=str(metrics.get("sessions", "—")) if metrics else "—")
        tokens = metrics.get("tokens_reported")
        self.metric_values["tokens"].configure(
            text=("—" if tokens is None else str(tokens)) if metrics else "—")
        self.metric_values["documents"].configure(text=str(len(documents)))

        total = corpus.get("document_count")
        self.coverage.render(topic.get("matched_count"), total)

        for child in self.limits_holder.winfo_children():
            child.destroy()
        limitations = result.get("limitations") or []
        if limitations:
            for item in limitations:
                label(self.limits_holder, f"• {item}", font=FONT_SMALL, fg=UI_TEXT_MUTED,
                      wraplength=600, justify="left").pack(anchor="w", pady=1)
        else:
            label(self.limits_holder, "Sin limitaciones adicionales reportadas por esta ejecución.",
                  font=FONT_SMALL, fg=UI_TEXT_MUTED).pack(anchor="w")

        storage = result.get("storage") or {}
        if storage.get("run_dir"):
            text = f"Resultados guardados en: {storage['run_dir']}"
            for error in storage.get("errors") or []:
                text += f"\nNo se pudo guardar: {error}"
        else:
            text = "La ejecución no reportó una carpeta de resultados."
        self.storage_text.configure(text=text)

        parts = [("Detalle de la ejecución", "h2")]
        if result.get("label"):
            parts.append((f"Aviso: {result['label']}\n", "warning"))
        if limitations:
            parts.append(("Limitaciones\n", "h3"))
            for item in limitations:
                parts.append((f"• {item}\n", "bullet"))
        if not result.get("mode") == "local_retrieval":
            parts.append((
                "Colección: 119 documentos del snapshot 2026-11-30 (OpenAlex y ALICIA/UNI); "
                "sin búsqueda bibliográfica en tiempo real.\n", "muted"))
        self._set_rich(self.summary_text, parts)

    def _render_task(self, result: dict) -> None:
        task = result.get("task")
        if not task:
            self._set_rich(self.task_text, [("No se pudo interpretar tu idea en esta ejecución.\n", "danger")])
            return
        constraints = task.get("constraints") or {}
        bits = []
        if constraints.get("months") is not None:
            bits.append(f"{constraints['months']} meses")
        if constraints.get("budget") is not None:
            bits.append(f"presupuesto S/{constraints['budget']}")
        if constraints.get("data_access"):
            bits.append(str(constraints["data_access"]))
        for item in constraints.get("data_constraints") or []:
            if isinstance(item, str) and item.strip():
                bits.append(item.strip())
        parts = [
            ("Tema interpretado: ", "label"), (f"{task.get('research_interest')}\n", "body"),
            ("Alcance: ", "label"), (f"{task.get('scope')}\n", "body"),
            ("Restricciones declaradas: ", "label"),
            (f"{', '.join(bits) if bits else 'ninguna explícita'}\n", "body"),
        ]
        unknowns = task.get("unknowns") or []
        if unknowns:
            parts.append(("Aspectos por definir\n", "h3"))
            for item in unknowns:
                parts.append((f"• {item}\n", "bullet"))
        questions = task.get("clarification_questions") or []
        if questions:
            parts.append(("Preguntas para continuar\n", "h3"))
            for item in questions:
                parts.append((f"• {item}\n", "bullet"))
        self._set_rich(self.task_text, parts)

    def _render_evidence(self, result: dict) -> None:
        for item in self.evidence_tree.get_children():
            self.evidence_tree.delete(item)
        evidence = result.get("evidence") or {}
        documents = evidence.get("documents") or result.get("documents") or []
        for doc in documents:
            score = doc.get("score")
            score_text = f"{float(score):.3f}" if isinstance(score, (int, float)) else "—"
            self.evidence_tree.insert(
                "", "end",
                values=(doc.get("document_id"), doc.get("title"), doc.get("year"),
                        score_text, doc.get("url")),
            )
        self.chart.render(documents)
        statistics = evidence.get("statistics") or result.get("statistics") or {}
        corpus = statistics.get("corpus") or {}
        topic = statistics.get("topic") or {}
        corpus_count = corpus.get("document_count", 119)
        matched = topic.get("matched_count")
        matched_text = f"{matched}/{corpus_count}" if isinstance(matched, int) else "no informado"
        self.evidence_stats.configure(
            text=(
                f"Documentos mostrados: {len(documents)} · Colección: {corpus_count} documentos "
                f"(snapshot 2026-11-30) · Coincidencias léxicas: {matched_text}. "
                "El score ordena coincidencias; no es probabilidad ni mide calidad científica."
            )
        )
        lines = evidence.get("research_lines") or result.get("research_lines") or []
        parts = [("Líneas preliminares de la FIIS", "h3"),
                 ("Contexto, no citas ni reconocimiento oficial.\n", "muted")]
        if lines:
            for line in lines:
                parts.append((f"• {line.get('name')}\n", "bullet"))
        else:
            parts.append(("Sin líneas de investigación preliminares disponibles.\n", "muted"))
        self._set_rich(self.lines_text, parts)

    def _render_proposal(self, result: dict) -> None:
        draft = result.get("draft") or {}
        selected = draft.get("selected")
        evidence = result.get("evidence") or {}
        docs = {
            doc.get("document_id"): doc
            for doc in (evidence.get("documents") or [])
            if isinstance(doc, dict) and doc.get("document_id")
        }
        for item in self.plan_tree.get_children():
            self.plan_tree.delete(item)
        for item in self.references_tree.get_children():
            self.references_tree.delete(item)
        for child in self.proposal_fields.winfo_children():
            child.destroy()
        for child in self.alternatives_holder.winfo_children():
            child.destroy()

        if not selected or not isinstance(selected, dict):
            self.proposal_title_label.configure(text="Sin propuesta completa")
            self._set_rich(self.proposal_text, [
                ("No se generó una propuesta completa en esta ejecución.\n", "warning"),
                ("Puedes responder las preguntas pendientes o explorar antecedentes.\n", "muted"),
            ])
            label(self.proposal_fields, "No hay campos de propuesta para mostrar.",
                  font=FONT_SMALL, fg=UI_TEXT_MUTED).pack(anchor="w")
            self.research_line_refs.configure(text="Sin líneas de investigación citadas.")
            return

        raw_refs = list(selected.get("reference_ids") or [])
        doc_refs, line_refs = split_reference_ids(
            raw_refs + list(selected.get("research_line_ids") or [])
        )
        self.proposal_title_label.configure(text=str(selected.get("title") or "Propuesta sin título"))
        for field, caption in (
            ("question", "Pregunta"), ("objective", "Objetivo"),
            ("methodology", "Metodología"), ("data_requirements", "Datos requeridos"),
        ):
            card = surface(self.proposal_fields, padding=12)
            card.pack(fill="x", pady=(0, 8))
            label(card.inner, caption.upper(), font=FONT_SMALL_BOLD, fg=UI_TEXT_MUTED).pack(anchor="w")
            label(card.inner, _stringify(selected.get(field)), font=FONT_BODY,
                  wraplength=520, justify="left").pack(anchor="w", pady=(3, 0))

        plan = selected.get("plan")
        if isinstance(plan, list) and plan:
            for item in plan:
                if isinstance(item, dict):
                    self.plan_tree.insert("", "end", values=(
                        item.get("activity") or "—",
                        item.get("start_week") if item.get("start_week") is not None else "—",
                        item.get("end_week") if item.get("end_week") is not None else "—",
                    ))
        else:
            self.plan_tree.insert("", "end", values=("Sin cronograma declarado", "—", "—"))

        for ref_id in selected.get("research_line_ids") or []:
            if ref_id not in line_refs:
                line_refs.append(ref_id)
        for ref_id in doc_refs:
            doc = docs.get(ref_id)
            if not doc:
                self.references_tree.insert("", "end", values=(ref_id, "No encontrado en el EvidencePack",
                                                               "—", "—", "—", "—"))
                continue
            has_content = bool(
                (isinstance(doc.get("abstract"), str) and doc.get("abstract").strip())
                or doc.get("abstract_available") is True
            )
            self.references_tree.insert("", "end", values=(
                ref_id, doc.get("title") or "—", doc.get("authors") or "—",
                doc.get("year") if doc.get("year") is not None else "—",
                doc.get("url") or "—", "sí" if has_content else "no",
            ))
        lines_by_id = {
            line.get("line_id"): line.get("name")
            for line in (evidence.get("research_lines") or [])
            if isinstance(line, dict) and line.get("line_id")
        }
        if line_refs:
            self.research_line_refs.configure(
                text="Líneas citadas (contexto, no bibliografía): " + "; ".join(
                    f"{line_id} — {lines_by_id.get(line_id) or 'no encontrada'}" for line_id in line_refs
                )
            )
        else:
            self.research_line_refs.configure(text="Sin líneas de investigación citadas.")

        alternatives = draft.get("alternatives") or []
        if alternatives:
            for alt in alternatives:
                if not isinstance(alt, dict):
                    continue
                card = surface(self.alternatives_holder, padding=12)
                card.pack(fill="x", pady=(0, 8))
                label(card.inner, str(alt.get("title") or "Alternativa sin título"),
                      font=FONT_SMALL_BOLD, fg=UI_ACCENT).pack(anchor="w")
                label(card.inner, f"Razón: {_stringify(alt.get('rationale'))}",
                      font=FONT_SMALL, fg=UI_TEXT_MUTED, wraplength=520,
                      justify="left").pack(anchor="w", pady=(2, 0))
                label(card.inner, f"Supuestos: {_stringify(alt.get('assumptions'))}",
                      font=FONT_SMALL, fg=UI_TEXT_MUTED, wraplength=520,
                      justify="left").pack(anchor="w")
                label(card.inner, f"Limitaciones: {_stringify(alt.get('limitations'))}",
                      font=FONT_SMALL, fg=UI_TEXT_MUTED, wraplength=520,
                      justify="left").pack(anchor="w")
        else:
            label(self.alternatives_holder, "Sin alternativas declaradas.",
                  font=FONT_SMALL, fg=UI_TEXT_MUTED).pack(anchor="w")

        parts = []
        for key, label_text in (
            ("title", "Título"), ("question", "Pregunta"), ("objective", "Objetivo"),
            ("methodology", "Metodología"), ("data_requirements", "Datos requeridos"),
            ("evaluation_metrics", "Métricas"), ("plan", "Cronograma"),
            ("reference_ids", "Referencias"), ("limitations", "Limitaciones"),
        ):
            parts.append((f"{label_text}", "label"))
            parts.append((": ", "muted"))
            parts.append((_stringify(selected.get(key)), "body"))
            parts.append(("\n", "body"))
        self._set_rich(self.proposal_text, parts)

    def _render_validation(self, result: dict) -> None:
        validation = result.get("validation")
        if validation is None:
            self._set_rich(self.validation_text, [
                ("La validación no se ejecutó en esta investigación.\n", "muted"),
            ])
            return
        status_labels = {"PASS": "Aprobada por los controles", "REVISE": "Requiere ajustes",
                         "INSUFFICIENT": "Evidencia insuficiente"}
        findings = [f for f in (validation.get("findings") or []) if isinstance(f, dict)]
        kind = status_kind(validation.get("status"))
        parts = [("Resultado", "label"),
                 (f": {status_labels.get(validation.get('status'), validation.get('status'))}\n",
                  "success" if kind == "success" else "warning" if kind == "warning" else "body")]
        for source_key, source_label in (
            ("deterministic", "Validación determinista"),
            ("semantic", "Auditoría semántica generativa"),
        ):
            group = [f for f in findings if finding_source(f) == source_key]
            if not group:
                continue
            parts.append((f"{source_label}\n", "h3"))
            for finding in group:
                problem, action, detail = finding_text_es(finding)
                severity = finding.get("severity") or "INFO"
                tag = {"CRITICAL": "danger", "WARNING": "warning"}.get(severity, "body")
                parts.append((f"[{severity}] {problem}\n", tag))
                if finding.get("pending"):
                    parts.append(("Pendiente: S2 no concluyó; no se verificó su resolución.\n", "warning"))
                parts.append((f"Acción: {action}\n", "body"))
                if detail:
                    parts.append((f"Detalle técnico: {detail}\n", "muted"))
        if not findings:
            parts.append(("Sin hallazgos reportados.\n", "muted"))
        self._set_rich(self.validation_text, parts)

    def _render_report(self, result: dict) -> None:
        report = result.get("report")
        if not report and result.get("mode") == "local_retrieval":
            report = export_markdown(result)
        self._set_rich(self.report_text, markdown_parts(report or "Sin informe."))

    def _render_activity(self, result: dict) -> None:
        parts = []
        attempts = result.get("attempts") or []
        if attempts:
            parts.append(("Intentos de API registrados\n", "h3"))
            for attempt in attempts:
                parts.append((
                    f"• Intento {attempt.get('attempt_index')} · fase {attempt.get('phase')} · "
                    f"HTTP {attempt.get('http_status')} · {attempt.get('error_type') or 'ok'} · "
                    f"{attempt.get('payload_bytes')} bytes\n", "bullet"))
        else:
            parts.append(("Sin intentos HTTP en esta ejecución.\n", "muted"))
        if self._activity_events:
            parts.append(("Eventos del pipeline\n", "h3"))
            for event in self._activity_events[-40:]:
                stage = STAGE_LABELS.get(str(event.get("stage") or ""), str(event.get("stage") or ""))
                parts.append((f"• {stage}: {event.get('summary')} [{event.get('status')}]\n", "faint"))
        self._set_rich(self.activity_text, parts)

    # ---------------------------------------------------------------- actions
    def _retry_with_answers(self) -> None:
        if not self._last_request or not self._result:
            return
        task = self._result.get("task") or {}
        questions = list(task.get("clarification_questions") or [])
        if not questions:
            findings = (self._result.get("validation") or {}).get("findings") or []
            questions = [finding_text_es(f)[1] for f in findings if isinstance(f, dict)]
        if not questions:
            questions = ["Añade datos, fuentes o precisiones que permitan una nueva ejecución."]
        answers = self._prompt_answers(questions)
        if answers is None:
            return
        base = self._last_request["query"]
        query = f"{base}\n\nPrecisiones para la nueva ejecución:\n{answers}"
        self.query.delete("1.0", "end")
        self.query.insert("1.0", query)
        self._start_local() if self._result.get("mode") == "local_retrieval" else self._start_live()

    def _prompt_answers(self, questions: list[str]) -> str | None:
        tk, ttk = self.tk, self.ttk
        window = tk.Toplevel(self.root)
        window.title("Aclaraciones")
        window.transient(self.root)
        window.grab_set()
        window.configure(bg=UI_BG)
        outer = tk.Frame(window, bg=UI_BG, padx=16, pady=16)
        outer.pack(fill="both", expand=True)
        card = surface(outer, padding=18)
        card.pack(fill="both", expand=True)
        label(card.inner, "Responde solo lo que quieras", font=FONT_TITLE).pack(anchor="w")
        label(card.inner, "El texto se añadirá a tu consulta como una nueva ejecución.",
              font=FONT_SMALL, fg=UI_TEXT_MUTED).pack(anchor="w", pady=(2, 8))
        for question in questions:
            label(card.inner, f"• {question}", font=FONT_SMALL, fg=UI_TEXT,
                  wraplength=520, justify="left").pack(anchor="w", pady=1)
        answers = tk.Text(card.inner, height=8, width=1, wrap="word", bd=0, relief="flat",
                          bg=UI_SURFACE, fg=UI_TEXT, font=FONT_BODY, padx=10, pady=8,
                          highlightthickness=1, highlightbackground=UI_BORDER)
        answers.pack(fill="both", expand=True, pady=(8, 0))
        outcome = {"value": None}

        def accept() -> None:
            outcome["value"] = answers.get("1.0", "end").strip()
            window.destroy()

        ttk.Button(card.inner, text="Aceptar", command=accept,
                   style="Primary.TButton").pack(anchor="e", pady=(10, 0))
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

    def _open_reference_link(self, _event=None) -> None:
        selection = self.references_tree.selection()
        if not selection:
            return
        url = _safe_http_url(self.references_tree.item(selection[0], "values")[4])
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


def _enable_dpi_awareness() -> None:
    """Make Tk render at native resolution instead of being bitmap-scaled by Windows."""
    try:
        import ctypes
    except Exception:  # noqa: BLE001
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def launch(argv=None) -> int:
    """Start the Tk event loop; return a diagnosable exit code when Tk is absent."""
    _enable_dpi_awareness()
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
