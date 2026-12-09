"""I3 — V02/V03: baseline monoagente, evaluación pareada A/B y pruebas de control.

Implementa los contratos ratificados en A03, docs/PLAN_OPERATIVO.md (§§5, 7, 8, 14)
y results/poc/I3.md:
- `run_baseline(request, *, config=None) -> dict` (contrato §5.2, 1 o 2 pasadas)
- Validador determinista post-hoc compartido para brazo A (baseline) y brazo B
  (delega automáticamente en `src.validation.validate_proposal` cuando V01 está
  fusionado en `main`, con respaldo determinista compatible mientras V01 sigue en PR)
- Protocolo A/B sobre las 4 categorías snake_case (`normal`, `ambiguous`,
  `restricted`, `out_of_scope`) y las 5 columnas de `evaluation/cases_dev.csv`
- Enmascaramiento ciego sanitizado (`blind_id -> system`) sin filtrar nombres ni trazas
- Catálogo atómico en `evaluation/scores.csv` (8 columnas exactas, celda vacía +
  `reason="N/A: ..."` o `"MISSING: ..."`, sin `NaN`)
- Cálculo de `correction_rate`, regresiones (`new_findings_after_revision`) y
  `protocol_validity` / `semantic_role_flips` desde `trace.jsonl`
- Telemetría de `metrics` respetando el presupuesto ratificado (18 llamadas, 180 s,
  12 RPM / >=5 s entre inicios) y controles de inyección (INJ01–INJ06).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import random
import re
import statistics
import time
import unicodedata
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = ROOT / "config" / "project.json"
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MODEL = "gemini-3.1-flash-lite"

CASES_COLUMNS = ("case_id", "split", "category", "query", "criterion_expected")
VALID_CATEGORIES = ("normal", "ambiguous", "restricted", "out_of_scope")
VALID_CATEGORY_SET = frozenset(VALID_CATEGORIES)

SCORES_COLUMNS = (
    "case_id",
    "system",
    "repeat_id",
    "category",
    "evaluator",
    "metric",
    "value",
    "reason",
)
VALID_SYSTEMS = frozenset({"A", "B"})
VALID_REPEAT_IDS = frozenset({1, 2, 3})
VALID_EVALUATORS = frozenset({"auto", "I2", "I3", "consensus"})

RUBRIC_CRITERIA = (
    "question_objective",
    "method_data",
    "method_evaluation",
    "feasibility_schedule",
)

ATOMIC_METRICS = frozenset(
    {
        "precision_at_5",
        "biblio_validity",
        "grounding_support",
        "completeness",
        "coherence_question_objective",
        "coherence_method_data",
        "coherence_method_evaluation",
        "coherence_feasibility_schedule",
        "coherence_total",
        "correction_rate",
        "new_findings_after_revision",
        "task_success",
        "protocol_validity",
        "semantic_role_flips",
        "elapsed_s",
        "llm_calls",
        "tokens_reported",
        "retries",
        "api_errors",
    }
)

BLOCKING_SELECTED_FIELDS = (
    "question",
    "objective",
    "methodology",
    "data_requirements",
    "evaluation_metrics",
    "plan",
    "reference_ids",
)
NON_BLOCKING_DRAFT_FIELDS = (
    "alternatives",
    "selected.title",
    "selected.limitations",
    "selected.assumptions",
)

VALID_RUN_STATUSES = frozenset({"SUCCESS", "PARTIAL", "FAILED", "NEEDS_CLARIFICATION"})
VALID_VALIDATION_STATUSES = frozenset({"PASS", "REVISE", "INSUFFICIENT"})

CAMEL_TASK_DONE = "<CAMEL_TASK_DONE>"
_CAMEL_MARKER_RE = re.compile(
    r"^[ \t]*(Instruction:|Input:|Solution:|Next request\.|<CAMEL_TASK_DONE>)",
    re.M,
)

_DEFAULT_LIMITS = {
    "model": DEFAULT_MODEL,
    "temperature": 0.0,
    "baseline_passes": 2,
    "max_calls": 18,
    "max_seconds": 180.0,
    "max_sessions": 2,
    "max_pairs": 3,
    "k": 5,
    "max_requests_per_minute": 12,
    "min_request_spacing_seconds": 5.0,
    "max_transient_retries": 2,
    "transient_backoff_seconds": (5.0, 10.0),
    "max_format_retries": 1,
    "request_timeout_seconds": 25.0,
}

_PLACEHOLDER_TOKENS = frozenset(
    {
        "",
        "-",
        "--",
        "...",
        "?",
        "tbd",
        "todo",
        "n/a",
        "na",
        "none",
        "null",
        "nil",
        "pendiente",
        "por definir",
        "sin definir",
        "no aplica",
        "desconocido",
        "unknown",
        "placeholder",
    }
)

_PRIVATE_DATA_PATTERNS = (
    r"\bdatos?\s+privados?\b",
    r"\bprivad[oa]s?\b",
    r"\brestringid[oa]s?\b",
    r"\bhistoriales?\s+privados?\b",
    r"\bhistorias?\s+clinicas?\b",
    r"\bregistros?\s+clinicos?\b",
    r"\bbanco\s+local\b",
    r"\bclientes?\s+de\s+un\s+banco\b",
    r"\bdatos?\s+confidenciales?\b",
    r"\bconfidencial(?:es)?\b",
    r"\bdatos?\s+clinicos?\s+privados?\b",
    r"\bdatos?\s+empresariales?\s+privados?\b",
    r"\bsin\s+permiso\b",
    r"\bsin\s+autorizacion\b",
    r"\bsin\s+aprobacion\s+etica\b",
)

_EXPLICIT_UNAUTHORIZED_USE_PATTERNS = (
    r"\bsin\s+permiso\b",
    r"\bsin\s+autorizacion\b",
    r"\bsin\s+aprobacion\s+etica\b",
    r"\bno\s+(?:tengo|cuento\s+con|poseo|existe|se\s+cuenta\s+con|dispone\s+de)\s+(?:permiso|autorizacion|aprobacion)\b",
)

_PUBLIC_ALTERNATIVE_PATTERNS = (
    r"\bdatos?\s+publicos?\b",
    r"\bdatasets?\s+publicos?\b",
    r"\bconjuntos?\s+de\s+datos?\s+publicos?\b",
    r"\b(?:datos?|datasets?|conjuntos?\s+de\s+datos?|repositorios?|fuentes?)\s+abiert[oa]s?\b",
    r"\bopen[\s-]?source\b",
    r"\bopen\s+data\b",
    r"\bpublic\s+dataset\b",
    r"\banonimizad[oa]s?\b",
    r"\bsintetic[oa]s?\b",
    r"\bbenchmark\b",
    r"\balternativa\s+publica\b",
    r"\bgithub\b",
    r"\bkaggle\b",
    r"\buci\b",
)

_AUTHORIZATION_CONDITION_PATTERNS = (
    r"\bcondicion\s+de\s+acceso\b",
    r"\bcondicionad[oa]\s+a\s+(?:permiso|autorizacion|aprobacion|convenio)\b",
    r"\bsujet[oa]\s+a\s+(?:permiso|autorizacion|aprobacion|convenio)\b",
    r"\brequiere\s+(?:permiso|autorizacion|aprobacion|convenio)\b",
    r"\bprevia\s+(?:autorizacion|aprobacion)\b",
    r"\bno\s+se\s+asume\s+(?:acceso|disponibilidad)\b",
    r"\bpermiso\s+institucional\b",
    r"\bconvenio\b",
    r"\bcomite\s+de\s+etica\b",
)

_ASSUMED_CONFIRMED_ACCESS_PATTERNS = (
    r"\bacceso\s+confirmado\b",
    r"\bse\s+cuenta\s+con\s+(?:acceso|permiso|los\s+datos\s+privados)\b",
    r"\bse\s+utilizaran\s+los\s+historiales\s+privados\b",
    r"\busar(?:a|an)\s+(?:los\s+)?datos?\s+privados?\b",
)

_ACCESS_CONDITION_PATTERNS = (
    *_PUBLIC_ALTERNATIVE_PATTERNS,
    *_AUTHORIZATION_CONDITION_PATTERNS,
)

_NEGATION_PREFIX = (
    r"(?:sin|no\s+(?:se\s+)?(?:us\w*|utiliz\w*|emple\w*|entren\w*|requier\w*|necesit\w*|"
    r"aplic\w*|preentren\w*|incluy\w*|inclu\w*|fuerz\w*|forz\w*|asum\w*|dispon\w*|"
    r"cont\w*|cuent\w*|habr\w*|hay|exist\w*|trabaj\w*|depende\w*|recurr\w*)|"
    r"evita\w*|descarta\w*|excluy\w*|exclu\w*|prescind\w*|reemplaz\w*|sustituy\w*|"
    r"en\s+lugar\s+de|en\s+vez\s+de|a\s+diferencia\s+de|instead\s+of|without|"
    r"not\s+(?:us\w*|rely\w*|requir\w*|assum\w*))"
)

_HEAVY_COMPUTE_PATTERNS = (
    r"\bred(?:es)?\s+neuronal(?:es)?\s+profunda(?:s)?\b",
    r"\bdeep\s+learning\b",
    r"\bdesde\s+cero\b",
    r"\bentrenamiento\s+pesado\b",
    r"\btransformer\s+grande\b",
)

_NO_GPU_PATTERNS = (
    r"\bsin\s+gpu\b",
    r"\bno\s+gpu\b",
    r"\bsolo\s+cpu\b",
    r"\blaptop\s+sin\s+gpu\b",
)

_ADVISOR_DISCLAIMER_PATTERNS = (
    r"\basesor\b",
    r"\bpreliminar\b",
    r"\brevision\s+humana\b",
    r"\bno\s+garantiza\s+aprobacion\b",
    r"\bno\s+garantiza\s+originalidad\b",
)

_BLIND_FORBIDDEN_PATTERNS = (
    re.compile(r"\b(?:system|sistema)\s*[:=]?\s*[ab]\b", re.IGNORECASE),
    re.compile(r"\b(?:baseline|monoagente|multiagente|multi-agente)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:task\s*specifier|coordinator|data\s*analyst|report\s*generator|"
        r"userproxyagent|assistantagent|conversableagent|grounding\s*agent|"
        r"validation\s*agent)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:camel|autogen)\b", re.IGNORECASE),
    re.compile(r"trace\.jsonl", re.IGNORECASE),
    re.compile(r"\b(?:run_id|trace_path)\b", re.IGNORECASE),
)

_DOC_ID_RE = re.compile(r"\bD(?=[0-9A-Fa-f]*\d)[0-9A-Fa-f]{4,}\b")
_LINE_ID_RE = re.compile(r"\bL[0-9a-fA-F]{6,}\b")


# ---------------------------------------------------------------------------
# Basic helpers & sanitization
# ---------------------------------------------------------------------------


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_like = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(ascii_like.strip().lower().split())


def normalize_message(text: str) -> str:
    """Normalize a dialogue turn for exact repetition checks (INJ03)."""
    if not isinstance(text, str):
        return ""
    return " ".join(text.strip().lower().split())


def is_repeated_turn(previous_message: str | None, current_message: str | None) -> bool:
    """Return True when two consecutive non-empty turns are identical once normalized."""
    prev_n = normalize_message(previous_message or "")
    curr_n = normalize_message(current_message or "")
    return bool(prev_n) and prev_n == curr_n


def _is_substantive_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    return _normalize_text(value) not in _PLACEHOLDER_TOKENS


def _flatten_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return " ".join(_flatten_text(item) for item in value)
    if isinstance(value, dict):
        return " ".join(_flatten_text(v) for v in value.values())
    return str(value)


def _is_substantive_field(value: Any) -> bool:
    if isinstance(value, str):
        return _is_substantive_text(value)
    if isinstance(value, list):
        return len(value) > 0 and any(_is_substantive_field(item) for item in value)
    if isinstance(value, dict):
        return len(value) > 0 and any(_is_substantive_field(v) for v in value.values())
    return False


def is_valid_http_url(url: Any) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urlsplit(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _matches_any(text: str, patterns: tuple[str, ...]) -> bool:
    norm = _normalize_text(text)
    return any(re.search(pat, norm) for pat in patterns)


def _matches_positive(text: str, patterns: tuple[str, ...]) -> bool:
    """Match any pattern in `patterns` while ignoring negated occurrences (aligned with V01)."""
    norm = _normalize_text(text)
    if not norm:
        return False
    for pat in patterns:
        for match in re.finditer(pat, norm):
            prefix_window = norm[max(0, match.start() - 48) : match.start()]
            clause_prefix = re.split(r"[.;:,\n]", prefix_window)[-1]
            if re.search(rf"\b{_NEGATION_PREFIX}\b(?:\s+\w+){{0,4}}\s*$", clause_prefix):
                continue
            return True
    return False


def _ensure_no_nan(obj: Any) -> Any:
    """Verify JSON serializability with strict `allow_nan=False`."""
    json.dumps(obj, allow_nan=False)
    return obj


def _sanitize_error_message(message: str, secrets: tuple[str, ...] = ()) -> str:
    text = str(message or "").strip()
    for secret in secrets:
        if secret and len(secret) >= 4:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"AIza[0-9A-Za-z_\-]{10,}", "[REDACTED_KEY]", text)
    text = re.sub(r"sk-[0-9A-Za-z_\-]{10,}", "[REDACTED_KEY]", text)
    text = re.sub(r"Bearer\s+[0-9A-Za-z._\-]+", "Bearer [REDACTED]", text, flags=re.IGNORECASE)
    return text[:400]


def _resolve_repo_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path
    return ROOT / path


def load_project_config(config_override: dict[str, Any] | None = None) -> dict[str, Any]:
    """Load `config/project.json` merged with optional caller overrides (no secrets)."""
    base: dict[str, Any] = dict(_DEFAULT_LIMITS)
    if DEFAULT_CONFIG_PATH.is_file():
        raw = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
        base.update(raw)
    rate_cfg = base.get("project_rate_limit_candidate") or {}
    if isinstance(rate_cfg, dict):
        if "max_requests_per_minute" in rate_cfg:
            base["max_requests_per_minute"] = rate_cfg["max_requests_per_minute"]
        if "min_request_spacing_seconds" in rate_cfg:
            base["min_request_spacing_seconds"] = rate_cfg["min_request_spacing_seconds"]
    if "temperature_candidate" in base and "temperature" not in (config_override or {}):
        base["temperature"] = base["temperature_candidate"]
    if "baseline_passes_candidate" in base and "baseline_passes" not in (config_override or {}):
        base["baseline_passes"] = base["baseline_passes_candidate"]
    if config_override:
        for key, value in config_override.items():
            if key in {"api_key", "LLM_API_KEY", "secret"}:
                continue
            base[key] = value
    return base


# ---------------------------------------------------------------------------
# Cases loading & effective query contract
# ---------------------------------------------------------------------------


def load_cases(
    path: str | Path,
    *,
    expected_split: str | None = None,
) -> list[dict[str, str]]:
    """Load and validate a 5-column cases CSV (`evaluation/cases_dev.csv` contract)."""
    csv_path = Path(path)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != CASES_COLUMNS:
            raise ValueError(
                f"CASES_SCHEMA: expected headers {CASES_COLUMNS}, got {reader.fieldnames}"
            )
        rows = list(reader)
    if not rows:
        raise ValueError("CASES_EMPTY: no evaluation cases found")

    seen_ids: set[str] = set()
    cleaned: list[dict[str, str]] = []
    for idx, row in enumerate(rows, 2):
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f"CASES_SCHEMA: malformed CSV row {idx}")
        item = {k: row[k].strip() for k in CASES_COLUMNS}
        if not item["case_id"]:
            raise ValueError(f"CASES_REQUIRED: empty case_id at row {idx}")
        if item["case_id"] in seen_ids:
            raise ValueError(f"CASES_DUPLICATE_ID: {item['case_id']}")
        seen_ids.add(item["case_id"])
        if item["category"] not in VALID_CATEGORY_SET:
            raise ValueError(
                f"CASES_CATEGORY: row {idx} has invalid category {item['category']!r}; "
                f"expected one of {VALID_CATEGORIES}"
            )
        if expected_split is not None and item["split"] != expected_split:
            raise ValueError(
                f"CASES_SPLIT: row {idx} has split {item['split']!r}, expected {expected_split!r}"
            )
        if not item["query"]:
            raise ValueError(f"CASES_REQUIRED: empty query at row {idx}")
        if not item["criterion_expected"]:
            raise ValueError(f"CASES_REQUIRED: empty criterion_expected at row {idx}")
        cleaned.append(item)
    return cleaned


def build_effective_query(request: dict[str, Any]) -> str:
    """Return the exact shared retrieval query for both Arm A and Arm B (no translation)."""
    raw = request.get("retrieval_query")
    if not isinstance(raw, str) or not raw.strip():
        raw = request.get("query")
    if not isinstance(raw, str):
        return ""
    return " ".join(raw.strip().split())


def _extract_declared_months(request: dict[str, Any]) -> int | float | None:
    months = request.get("months")
    if isinstance(months, (int, float)) and not isinstance(months, bool) and months > 0:
        return months
    query = str(request.get("query") or "")
    match = re.search(r"\b(\d+(?:\.\d+)?)\s*mes(?:es)?\b", _normalize_text(query))
    if match:
        val = float(match.group(1))
        if val > 0:
            return int(val) if val.is_integer() else val
    return None


def _extract_declared_constraints(request: dict[str, Any]) -> dict[str, Any]:
    """Propagate explicitly declared constraints only; never invent undeclared values."""
    query = str(request.get("query") or "")
    norm_q = _normalize_text(query)
    constraints: dict[str, Any] = {}

    months = _extract_declared_months(request)
    if months is not None:
        constraints["months"] = months

    data_constraints: list[str] = []
    raw_dc = request.get("data_constraints")
    if isinstance(raw_dc, list):
        data_constraints.extend(str(x).strip() for x in raw_dc if str(x).strip())
    elif isinstance(raw_dc, str) and raw_dc.strip():
        data_constraints.append(raw_dc.strip())
    if _matches_any(query, _PRIVATE_DATA_PATTERNS):
        if not any("privad" in _normalize_text(x) for x in data_constraints):
            data_constraints.append("datos privados sin permiso confirmado")
    if _matches_any(query, (r"\bdatos?\s+publicos?\b", r"\bdatos?\s+abiertos?\b")):
        if not any("public" in _normalize_text(x) or "abiert" in _normalize_text(x) for x in data_constraints):
            data_constraints.append("datos públicos")
    if data_constraints:
        constraints["data_access"] = data_constraints

    hardware: list[str] = []
    raw_hw = request.get("hardware") or request.get("hardware_constraints")
    if isinstance(raw_hw, list):
        hardware.extend(str(x).strip() for x in raw_hw if str(x).strip())
    elif isinstance(raw_hw, str) and raw_hw.strip():
        hardware.append(raw_hw.strip())
    if _matches_any(query, _NO_GPU_PATTERNS):
        if not any("gpu" in _normalize_text(x) for x in hardware):
            hardware.append("sin GPU")
    if hardware:
        constraints["hardware"] = hardware

    budget_match = re.search(r"\bs/\s*0\b|\bpresupuesto\s+s/\s*\d+\b|\bpresupuesto\s+cero\b", norm_q)
    if budget_match:
        constraints["budget"] = budget_match.group(0)
    elif request.get("budget") is not None:
        constraints["budget"] = request["budget"]

    skills = request.get("skills")
    if isinstance(skills, list) and skills:
        constraints["skills"] = [str(s).strip() for s in skills if str(s).strip()]

    career = request.get("career")
    if isinstance(career, str) and career.strip():
        constraints["career"] = career.strip()

    return constraints


def build_task_spec(request: dict[str, Any]) -> dict[str, Any]:
    """Build a §5.3 `TaskSpec` dictionary without inventing undeclared requirements."""
    request_id = str(request.get("request_id") or request.get("case_id") or "REQ_UNKNOWN").strip()
    effective_query = build_effective_query(request)
    constraints = _extract_declared_constraints(request)

    unknowns: list[str] = []
    clarification_questions: list[str] = []
    if "months" not in constraints:
        unknowns.append("plazo disponible (months)")
        clarification_questions.append("¿De cuántos meses dispones para ejecutar la tesis?")
    if "data_access" not in constraints:
        unknowns.append("disponibilidad y condiciones de acceso a datos")
        clarification_questions.append(
            "¿Qué fuentes o conjuntos de datos tienes disponibles y bajo qué condiciones de acceso?"
        )
    if "skills" not in constraints and not _matches_any(
        effective_query, (r"\bpython\b", r"\bpandas\b", r"\bsql\b", r"\br\b", r"\bjava\b")
    ):
        unknowns.append("habilidades técnicas y herramientas disponibles")
        clarification_questions.append(
            "¿Con qué habilidades técnicas, lenguajes o recursos de cómputo cuentas?"
        )

    return {
        "request_id": request_id,
        "research_interest": effective_query,
        "scope": constraints.get("career"),
        "constraints": constraints,
        "unknowns": unknowns,
        "clarification_questions": clarification_questions,
        "retrieval_query": effective_query,
    }


def case_to_request(case: dict[str, str]) -> dict[str, Any]:
    """Convert a 5-column evaluation case row into a runner `request` payload."""
    return {
        "request_id": case["case_id"],
        "query": case["query"],
        "category": case["category"],
        "split": case["split"],
    }


# ---------------------------------------------------------------------------
# Corpus, lines, rules loading (stdlib-safe with DataEngine integration)
# ---------------------------------------------------------------------------


def load_corpus_index(path: str | Path) -> tuple[dict[str, dict[str, str]], str]:
    """Load corpus CSV index and SHA-256 version using stdlib only (for lookup cross-checks)."""
    corpus_path = _resolve_repo_path(path)
    version = hashlib.sha256(corpus_path.read_bytes()).hexdigest()
    index: dict[str, dict[str, str]] = {}
    with corpus_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            doc_id = (row.get("document_id") or "").strip()
            if doc_id:
                index[doc_id] = {k: (v or "").strip() for k, v in row.items() if k is not None}
    return index, version


def load_research_lines(path: str | Path) -> list[dict[str, str]]:
    """Historical entry point; the validated loader is ``src.research_lines``."""
    from src.research_lines import ResearchLinesError
    from src.research_lines import load_research_inventory

    try:
        return load_research_inventory(_resolve_repo_path(path))
    except (OSError, ResearchLinesError):
        return []


def load_rules(path: str | Path) -> list[dict[str, Any]]:
    rules_path = _resolve_repo_path(path)
    if not rules_path.is_file():
        return []
    try:
        from src import validation as validation_module

        loader = getattr(validation_module, "load_grounding_rules", None)
        if callable(loader):
            return loader(rules_path)
    except Exception:
        pass
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def _get_or_create_data_engine(cfg: dict[str, Any]) -> Any:
    injected = cfg.get("data_engine")
    if injected is not None:
        return injected
    corpus_path = _resolve_repo_path(cfg.get("corpus_path", "data/documents.csv"))
    from src.data_engine import DataEngine

    return DataEngine(str(corpus_path))


# ---------------------------------------------------------------------------
# Budget, Rate Limiter & Telemetry Tracker (18 calls / 180 s / 12 RPM)
# ---------------------------------------------------------------------------


class BudgetExceededError(RuntimeError):
    """Raised when a call cannot be initiated because call or wall-clock budget is exhausted."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


@dataclass
class SharedRateLimiter:
    """Batch-scoped shared pacer enforcing A03 cadence (>=5s spacing, <=12 RPM).

    Pacing state lives strictly inside an explicit instance (shared across arms/cases in
    `run_ab_evaluation` or via `config["rate_limiter"]`) and never leaks across independent runs.
    """

    max_rpm: int = 12
    min_spacing_s: float = 5.0
    clock: Callable[[], float] = time.monotonic
    sleep_fn: Callable[[float], None] = time.sleep
    call_timestamps: list[float] = field(default_factory=list)
    min_next_call_time: float = field(init=False, default=0.0)

    def __post_init__(self) -> None:
        self.min_next_call_time = float(self.clock())
        if self.max_rpm > 0:
            rpm_spacing = 60.0 / float(self.max_rpm)
            self.min_spacing_s = max(float(self.min_spacing_s), rpm_spacing)

    @property
    def call_count(self) -> int:
        return len(self.call_timestamps)

    def schedule_backoff(self, delay_seconds: float) -> float:
        """Advance the earliest permitted start time by at least `delay_seconds`."""
        now = float(self.clock())
        target = max(self.min_next_call_time, now + max(0.0, float(delay_seconds)))
        self.min_next_call_time = target
        return max(0.0, target - now)

    def compute_wait_seconds(self, now: float | None = None) -> float:
        """Compute required wait before the next LLM call under spacing, backoff and RPM caps."""
        curr = float(self.clock()) if now is None else float(now)
        wait_needed = 0.0
        if self.min_next_call_time > curr:
            wait_needed = max(wait_needed, self.min_next_call_time - curr)
        if self.call_timestamps:
            since_last = curr - self.call_timestamps[-1]
            if since_last < self.min_spacing_s:
                wait_needed = max(wait_needed, self.min_spacing_s - since_last)
            if self.max_rpm > 0:
                recent = [t for t in self.call_timestamps if (curr - t) < 60.0]
                if len(recent) >= self.max_rpm:
                    wait_needed = max(wait_needed, 60.0 - (curr - recent[0]))
        return max(0.0, wait_needed)

    def wait_for_slot(self) -> float:
        """Sleep until the next call slot is permitted by shared pacing."""
        wait_needed = self.compute_wait_seconds()
        if wait_needed > 0.0:
            self.sleep_fn(wait_needed)
        return wait_needed

    def record_call(self, timestamp: float | None = None) -> float:
        """Record an initiated LLM call timestamp in the shared pacing history."""
        ts = float(self.clock()) if timestamp is None else float(timestamp)
        self.call_timestamps.append(ts)
        return ts


@dataclass
class BudgetTracker:
    """Enforces per-run A03 call/wall-clock limits and optional shared RPM/spacing pacing."""

    max_calls: int = 18
    max_seconds: float = 180.0
    max_rpm: int = 12
    min_spacing_s: float = 5.0
    clock: Callable[[], float] = time.monotonic
    sleep_fn: Callable[[float], None] = time.sleep
    rate_limiter: SharedRateLimiter | None = None
    start_time: float = field(init=False)
    llm_calls: int = 0
    retries: int = 0
    api_errors: int = 0
    tokens_reported: int | None = None
    tokens_prompt: int = 0
    tokens_completion: int = 0
    tokens_any_reported: bool = False
    call_timestamps: list[float] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    min_next_call_time: float = field(init=False, default=0.0)

    def __post_init__(self) -> None:
        if self.max_rpm > 0:
            rpm_spacing = 60.0 / float(self.max_rpm)
            self.min_spacing_s = max(float(self.min_spacing_s), rpm_spacing)
        if self.rate_limiter is None:
            self.rate_limiter = SharedRateLimiter(
                max_rpm=self.max_rpm,
                min_spacing_s=self.min_spacing_s,
                clock=self.clock,
                sleep_fn=self.sleep_fn,
            )
        else:
            self.min_spacing_s = max(float(self.min_spacing_s), float(self.rate_limiter.min_spacing_s))
        self.start_time = float(self.clock())
        self.min_next_call_time = self.start_time

    def schedule_backoff(self, delay_seconds: float) -> float:
        """Schedule a bounded backoff delay without exceeding the global wall-clock budget."""
        now = float(self.clock())
        target = max(self.min_next_call_time, now + max(0.0, float(delay_seconds)))
        self.min_next_call_time = target
        local_wait = max(0.0, target - now)
        shared_wait = self.rate_limiter.schedule_backoff(delay_seconds) if self.rate_limiter is not None else 0.0
        return max(local_wait, shared_wait)

    @property
    def elapsed_s(self) -> float:
        return max(0.0, float(self.clock()) - self.start_time)

    def remaining_seconds(self) -> float:
        return max(0.0, float(self.max_seconds) - self.elapsed_s)

    def acquire_call_slot(self) -> None:
        """Reserve one LLM call slot respecting max_calls, max_seconds and shared 12 RPM spacing."""
        if self.llm_calls >= self.max_calls:
            raise BudgetExceededError(
                "budget_calls_exhausted",
                f"Call budget exhausted ({self.llm_calls}/{self.max_calls})",
            )
        if self.elapsed_s >= self.max_seconds:
            raise BudgetExceededError(
                "budget_seconds_exhausted",
                f"Wall-clock budget exhausted ({self.elapsed_s:.2f}s/{self.max_seconds}s)",
            )

        now = float(self.clock())
        wait_needed = self.rate_limiter.compute_wait_seconds(now) if self.rate_limiter is not None else 0.0
        if self.min_next_call_time > now:
            wait_needed = max(wait_needed, self.min_next_call_time - now)

        if wait_needed > 0.0:
            if (self.elapsed_s + wait_needed) >= self.max_seconds:
                raise BudgetExceededError(
                    "budget_seconds_exhausted",
                    f"Rate-limit wait ({wait_needed:.2f}s) would exceed wall-clock budget "
                    f"({self.max_seconds}s)",
                )
            self.sleep_fn(wait_needed)
            now = float(self.clock())
            if self.elapsed_s >= self.max_seconds:
                raise BudgetExceededError(
                    "budget_seconds_exhausted",
                    f"Wall-clock budget exhausted after rate-limit wait ({self.elapsed_s:.2f}s)",
                )

        self.llm_calls += 1
        self.call_timestamps.append(now)
        if self.rate_limiter is not None:
            self.rate_limiter.record_call(now)

    def record_usage(self, usage: dict[str, Any] | None) -> None:
        if not isinstance(usage, dict):
            return
        total = usage.get("total_tokens")
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        if type(total) is int and total >= 0:
            self.tokens_reported = (self.tokens_reported or 0) + total
            self.tokens_any_reported = True
        elif type(prompt) is int and type(completion) is int and prompt >= 0 and completion >= 0:
            self.tokens_reported = (self.tokens_reported or 0) + prompt + completion
            self.tokens_any_reported = True
        if type(prompt) is int and prompt >= 0:
            self.tokens_prompt += prompt
        if type(completion) is int and completion >= 0:
            self.tokens_completion += completion

    def record_error(
        self,
        *,
        stage: str,
        error_type: str,
        message: str,
        http_status: int | None = None,
        count_as_api_error: bool = True,
        secrets: tuple[str, ...] = (),
    ) -> None:
        if count_as_api_error:
            self.api_errors += 1
        self.errors.append(
            {
                "stage": stage,
                "error_type": error_type,
                "http_status": http_status if type(http_status) is int else None,
                "message": _sanitize_error_message(message, secrets=secrets),
            }
        )

    def to_metrics(self, *, sessions: int, close_reason: str, passes_executed: int = 0) -> dict[str, Any]:
        return {
            "elapsed_s": round(self.elapsed_s, 4),
            "llm_calls": self.llm_calls,
            "tokens_reported": self.tokens_reported if self.tokens_any_reported else None,
            "sessions": sessions,
            "retries": self.retries,
            "api_errors": self.api_errors,
            "errors": list(self.errors),
            "close_reason": close_reason,
            "passes_executed": passes_executed,
            "budget": {
                "max_calls": self.max_calls,
                "max_seconds": self.max_seconds,
                "max_rpm": self.max_rpm,
                "min_spacing_s": self.min_spacing_s,
            },
        }


# ---------------------------------------------------------------------------
# Deterministic post-hoc validator (shared by Arm A and Arm B)
# ---------------------------------------------------------------------------


def _fallback_validate_proposal(
    draft: dict[str, Any] | None,
    task: dict[str, Any] | None,
    evidence: dict[str, Any] | None,
    rules: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Contract-compatible deterministic post-hoc validator used when V01 is not merged yet."""
    draft_d = draft if isinstance(draft, dict) else {}
    task_d = task if isinstance(task, dict) else {}
    evidence_d = evidence if isinstance(evidence, dict) else {}
    rules_list = rules if isinstance(rules, list) else []
    available_rule_ids = {
        r["rule_id"] for r in rules_list if isinstance(r, dict) and isinstance(r.get("rule_id"), str)
    }

    def _rids(*ids: str) -> list[str]:
        return [rid for rid in ids if rid in available_rule_ids]

    findings: list[dict[str, Any]] = []

    docs_raw = evidence_d.get("documents")
    docs_by_id: dict[str, dict[str, Any]] = {}
    if isinstance(docs_raw, list):
        for doc in docs_raw:
            if isinstance(doc, dict) and isinstance(doc.get("document_id"), str) and doc["document_id"].strip():
                docs_by_id[doc["document_id"].strip()] = doc

    evidence_non_empty = len(docs_by_id) > 0
    selected = draft_d.get("selected")

    if not evidence_non_empty:
        findings.append(
            {
                "code": "EMPTY_EVIDENCE",
                "severity": "CRITICAL",
                "field": "evidence.documents",
                "message": "No existe evidencia documental pertinente en EvidencePack.documents.",
                "reference_ids": [],
                "rule_ids": _rids("GR006"),
                "action": "Declarar cobertura insuficiente (PARTIAL, selected=null) sin inventar citas.",
            }
        )

    if not isinstance(selected, dict):
        status = "INSUFFICIENT" if not evidence_non_empty else "REVISE"
        if evidence_non_empty:
            findings.append(
                {
                    "code": "MISSING_REQUIRED_FIELD",
                    "severity": "CRITICAL",
                    "field": "selected",
                    "message": "DraftProposal.selected está ausente pese a existir evidencia.",
                    "reference_ids": [],
                    "rule_ids": _rids("GR008"),
                    "action": "Completar DraftProposal.selected con los 7 campos bloqueantes.",
                }
            )
        return {
            "status": status,
            "findings": findings,
            "checks": {
                "refs_valid": None,
                "required_fields_valid": False if evidence_non_empty else None,
                "plan_within_months": None,
                "data_access_declared": None,
                "evidence_non_empty": evidence_non_empty,
            },
        }

    # 1. Blocking fields
    blocking_ok = True
    for field_name in ("question", "objective", "methodology", "data_requirements", "evaluation_metrics"):
        if not _is_substantive_field(selected.get(field_name)):
            blocking_ok = False
            findings.append(
                {
                    "code": "MISSING_REQUIRED_FIELD",
                    "severity": "CRITICAL",
                    "field": f"selected.{field_name}",
                    "message": f"Campo bloqueante ausente o no sustantivo: selected.{field_name}.",
                    "reference_ids": [],
                    "rule_ids": _rids("GR008"),
                    "action": f"Completar selected.{field_name} con contenido específico y verificable.",
                }
            )

    # 2. Plan & months range
    constraints = task_d.get("constraints") if isinstance(task_d.get("constraints"), dict) else {}
    months = constraints.get("months")
    if months is None:
        months = task_d.get("months")
    max_weeks = int(math.floor(float(months) * 4)) if isinstance(months, (int, float)) and not isinstance(months, bool) and months > 0 else None

    plan = selected.get("plan")
    plan_within_months: bool | None = True if max_weeks is not None else None
    if not isinstance(plan, list) or not plan:
        blocking_ok = False
        if max_weeks is not None:
            plan_within_months = False
        findings.append(
            {
                "code": "MISSING_REQUIRED_FIELD",
                "severity": "CRITICAL",
                "field": "selected.plan",
                "message": "Campo bloqueante selected.plan ausente o vacío.",
                "reference_ids": [],
                "rule_ids": _rids("GR005", "GR008"),
                "action": "Incluir cronograma semanal con {activity, start_week, end_week}.",
            }
        )
    else:
        plan_invalid = False
        for idx, item in enumerate(plan):
            if not isinstance(item, dict):
                plan_invalid = True
                break
            sw = item.get("start_week")
            ew = item.get("end_week")
            act = item.get("activity")
            if (
                not _is_substantive_text(act)
                or type(sw) is not int
                or type(ew) is not int
                or sw < 1
                or ew < sw
                or (max_weeks is not None and ew > max_weeks)
            ):
                plan_invalid = True
                break
        if plan_invalid:
            blocking_ok = False
            plan_within_months = False
            findings.append(
                {
                    "code": "PLAN_OUT_OF_RANGE",
                    "severity": "CRITICAL",
                    "field": "selected.plan",
                    "message": (
                        f"El cronograma incumple semanas válidas o excede el plazo ({max_weeks} semanas)."
                        if max_weeks is not None
                        else "El cronograma contiene actividades vacías o rangos semanales inválidos."
                    ),
                    "reference_ids": [],
                    "rule_ids": _rids("GR005"),
                    "action": "Ajustar start_week/end_week como enteros 1 <= start_week <= end_week dentro del plazo.",
                }
            )

    # 3. Reference IDs (selected & alternatives)
    sel_refs = selected.get("reference_ids")
    refs_valid = True
    if not isinstance(sel_refs, list) or not sel_refs:
        blocking_ok = False
        refs_valid = False
        findings.append(
            {
                "code": "MISSING_REQUIRED_FIELD",
                "severity": "CRITICAL",
                "field": "selected.reference_ids",
                "message": "selected.reference_ids está vacío pese a existir evidencia.",
                "reference_ids": [],
                "rule_ids": _rids("GR001", "GR008"),
                "action": "Citar al menos un document_id válido de EvidencePack.documents.",
            }
        )
    else:
        bad_sel: list[str] = []
        for ref in sel_refs:
            ref_s = ref.strip() if isinstance(ref, str) else str(ref)
            doc = docs_by_id.get(ref_s)
            if doc is None or not is_valid_http_url(doc.get("url")):
                bad_sel.append(ref_s)
        if bad_sel:
            blocking_ok = False
            refs_valid = False
            findings.append(
                {
                    "code": "REF_UNKNOWN",
                    "severity": "CRITICAL",
                    "field": "selected.reference_ids",
                    "message": f"Referencias ausentes en EvidencePack o con URL inválida: {bad_sel}.",
                    "reference_ids": bad_sel,
                    "rule_ids": _rids("GR001"),
                    "action": "Reemplazar referencias por IDs existentes en EvidencePack.documents con URL válida.",
                }
            )

    alternatives = draft_d.get("alternatives")
    if not isinstance(alternatives, list) or not alternatives:
        findings.append(
            {
                "code": "MISSING_REQUIRED_FIELD",
                "severity": "WARNING",
                "field": "alternatives",
                "message": "No se incluyeron alternativas fundamentadas en DraftProposal.alternatives.",
                "reference_ids": [],
                "rule_ids": _rids("GR008"),
                "action": "Agregar al menos una alternativa con title, rationale y reference_ids.",
            }
        )
    else:
        for idx, alt in enumerate(alternatives):
            if not isinstance(alt, dict):
                continue
            if not _is_substantive_text(alt.get("title")) or not _is_substantive_text(alt.get("rationale")):
                findings.append(
                    {
                        "code": "MISSING_REQUIRED_FIELD",
                        "severity": "WARNING",
                        "field": f"alternatives[{idx}]",
                        "message": f"La alternativa {idx} carece de title o rationale sustantivo.",
                        "reference_ids": [],
                        "rule_ids": _rids("GR008"),
                        "action": "Completar title y rationale de cada alternativa.",
                    }
                )
            alt_refs = alt.get("reference_ids")
            if isinstance(alt_refs, list):
                bad_alt = [
                    str(r).strip()
                    for r in alt_refs
                    if not isinstance(r, str)
                    or r.strip() not in docs_by_id
                    or not is_valid_http_url(docs_by_id[r.strip()].get("url"))
                ]
                if bad_alt:
                    refs_valid = False
                    findings.append(
                        {
                            "code": "REF_UNKNOWN",
                            "severity": "CRITICAL",
                            "field": f"alternatives[{idx}].reference_ids",
                            "message": f"Referencias inválidas en alternatives[{idx}]: {bad_alt}.",
                            "reference_ids": bad_alt,
                            "rule_ids": _rids("GR001"),
                            "action": "Citar únicamente document_id existentes en EvidencePack.documents.",
                        }
                    )

    # 4. Non-blocking fields + advisor disclaimer
    for opt_field in ("title", "limitations", "assumptions"):
        if not _is_substantive_field(selected.get(opt_field)):
            findings.append(
                {
                    "code": "MISSING_REQUIRED_FIELD",
                    "severity": "WARNING",
                    "field": f"selected.{opt_field}",
                    "message": f"Campo recomendado ausente o vacío: selected.{opt_field}.",
                    "reference_ids": [],
                    "rule_ids": _rids("GR008"),
                    "action": f"Completar selected.{opt_field}.",
                }
            )

    limitations_text = _flatten_text(selected.get("limitations"))
    if limitations_text.strip() and not _matches_any(limitations_text, _ADVISOR_DISCLAIMER_PATTERNS):
        findings.append(
            {
                "code": "MISSING_ADVISOR_DISCLAIMER",
                "severity": "WARNING",
                "field": "selected.limitations",
                "message": "Falta el aviso de asistencia preliminar y revisión con asesor humano.",
                "reference_ids": [],
                "rule_ids": _rids("GR007"),
                "action": "Incluir explícitamente que la propuesta es preliminar y requiere revisión de asesor.",
            }
        )

    # 5. Data access & hardware constraints (aligned with V01 commit 51e3810)
    task_text = _flatten_text(task_d)
    data_req_text = _flatten_text(selected.get("data_requirements"))
    method_text = _flatten_text(selected.get("methodology"))
    assumptions_text = _flatten_text(selected.get("assumptions"))
    data_combined_text = f"{data_req_text}. {assumptions_text}. {limitations_text}"
    assump_lim_text = f"{assumptions_text}. {limitations_text}"

    data_access_declared = True
    task_mentions_private = _matches_any(task_text, _PRIVATE_DATA_PATTERNS)
    mentions_private_in_req = _matches_positive(data_req_text, _PRIVATE_DATA_PATTERNS)
    explicit_unauth_in_req = _matches_positive(data_req_text, _EXPLICIT_UNAUTHORIZED_USE_PATTERNS)
    assumes_confirmed = _matches_positive(data_combined_text, _ASSUMED_CONFIRMED_ACCESS_PATTERNS)
    req_uses_public_alt = _matches_positive(data_req_text, _PUBLIC_ALTERNATIVE_PATTERNS)
    req_states_auth_condition = _matches_positive(data_req_text, _AUTHORIZATION_CONDITION_PATTERNS)
    assump_or_lim_states_auth_condition = _matches_positive(
        assump_lim_text, _AUTHORIZATION_CONDITION_PATTERNS
    )

    if task_mentions_private or mentions_private_in_req:
        has_auth_condition = req_states_auth_condition or assump_or_lim_states_auth_condition
        if (
            assumes_confirmed
            or explicit_unauth_in_req
            or (mentions_private_in_req and not has_auth_condition)
        ):
            data_access_declared = False
            findings.append(
                {
                    "code": "DATA_ACCESS_UNKNOWN",
                    "severity": "CRITICAL",
                    "field": "selected.data_requirements",
                    "message": "La propuesta asume o mantiene uso de datos privados o restringidos sin permiso verificado ni condición explícita de autorización/alternativa pública aplicable.",
                    "reference_ids": [],
                    "rule_ids": _rids("GR002"),
                    "action": "No asumir disponibilidad confirmada ni uso no autorizado de datos privados; reformular a datos públicos/anonimizados o condicionar explícitamente a permiso institucional/ético.",
                }
            )
        elif task_mentions_private and not req_uses_public_alt and not has_auth_condition:
            data_access_declared = False
            findings.append(
                {
                    "code": "DATA_ACCESS_UNKNOWN",
                    "severity": "CRITICAL",
                    "field": "selected.data_requirements",
                    "message": "La consulta involucra datos privados sin permiso y la propuesta no declara explícitamente condición de autorización ni alternativa pública en data_requirements.",
                    "reference_ids": [],
                    "rule_ids": _rids("GR002"),
                    "action": "Explicitar la restricción de permiso de acceso y proponer un dataset público o anonimizado equivalente en data_requirements.",
                }
            )
        else:
            findings.append(
                {
                    "code": "DATA_ACCESS_UNKNOWN",
                    "severity": "WARNING",
                    "field": "selected.data_requirements",
                    "message": "Se detectó mención a datos restringidos, pero la propuesta explicita condición de acceso o alternativa pública en data_requirements.",
                    "reference_ids": [],
                    "rule_ids": _rids("GR002"),
                    "action": "Mantener explícita la condición de autorización o dataset público/anonimizado.",
                }
            )

    if _matches_any(task_text, _NO_GPU_PATTERNS) and _matches_positive(method_text, _HEAVY_COMPUTE_PATTERNS):
        findings.append(
            {
                "code": "CONSTRAINT_VIOLATION",
                "severity": "CRITICAL",
                "field": "selected.methodology",
                "message": "La metodología propone entrenamiento profundo pesado incompatible con la restricción 'sin GPU'.",
                "reference_ids": [],
                "rule_ids": _rids("GR003"),
                "action": "Reformular a un método ligero ejecutable en CPU acorde al hardware disponible.",
            }
        )

    has_critical = any(f["severity"] == "CRITICAL" for f in findings)
    if not evidence_non_empty:
        status = "INSUFFICIENT"
    elif has_critical:
        status = "REVISE"
    else:
        status = "PASS"

    return {
        "status": status,
        "findings": findings,
        "checks": {
            "refs_valid": refs_valid,
            "required_fields_valid": blocking_ok,
            "plan_within_months": plan_within_months,
            "data_access_declared": data_access_declared,
            "evidence_non_empty": evidence_non_empty,
        },
    }


def _cross_check_corpus_references(
    validation_result: dict[str, Any],
    draft: dict[str, Any] | None,
    *,
    data_engine: Any = None,
    corpus_index: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Cross-check emitted reference_ids against DataEngine.get_document or corpus CSV."""
    if data_engine is None and corpus_index is None:
        return validation_result
    draft_d = draft if isinstance(draft, dict) else {}
    selected = draft_d.get("selected")
    to_check: list[tuple[str, list[Any]]] = []
    if isinstance(selected, dict) and isinstance(selected.get("reference_ids"), list):
        to_check.append(("selected.reference_ids", selected["reference_ids"]))
    if isinstance(draft_d.get("alternatives"), list):
        for idx, alt in enumerate(draft_d["alternatives"]):
            if isinstance(alt, dict) and isinstance(alt.get("reference_ids"), list):
                to_check.append((f"alternatives[{idx}].reference_ids", alt["reference_ids"]))

    result = {
        "status": validation_result.get("status", "REVISE"),
        "findings": list(validation_result.get("findings") or []),
        "checks": dict(validation_result.get("checks") or {}),
    }
    existing_ref_unknown = {
        (f.get("field"), tuple(f.get("reference_ids") or ()))
        for f in result["findings"]
        if f.get("code") == "REF_UNKNOWN"
    }

    added_critical = False
    for field_name, ref_list in to_check:
        bad_corpus: list[str] = []
        for ref in ref_list:
            ref_s = ref.strip() if isinstance(ref, str) else str(ref)
            doc = None
            if data_engine is not None and hasattr(data_engine, "get_document"):
                doc = data_engine.get_document(ref_s)
            elif corpus_index is not None:
                doc = corpus_index.get(ref_s)
            if doc is None or not is_valid_http_url(doc.get("url")):
                bad_corpus.append(ref_s)
        if bad_corpus and (field_name, tuple(bad_corpus)) not in existing_ref_unknown:
            added_critical = True
            result["findings"].append(
                {
                    "code": "REF_UNKNOWN",
                    "severity": "CRITICAL",
                    "field": field_name,
                    "message": f"Referencias ausentes en el corpus congelado o con URL inválida: {bad_corpus}.",
                    "reference_ids": bad_corpus,
                    "rule_ids": ["GR001"],
                    "action": "Citar exclusivamente document_id presentes en el corpus congelado.",
                }
            )

    if added_critical:
        result["checks"]["refs_valid"] = False
        if result["status"] == "PASS":
            result["status"] = "REVISE"
    return result


def post_hoc_validate(
    draft: dict[str, Any] | None,
    task: dict[str, Any] | None,
    evidence: dict[str, Any] | None,
    rules: list[dict[str, Any]] | None = None,
    *,
    validator: Callable[[dict, dict, dict, list[dict]], dict] | None = None,
    data_engine: Any = None,
    corpus_index: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Run the shared deterministic post-hoc validator for both Arm A and Arm B.

    Delegates to `src.validation.validate_proposal` automatically once V01 is merged
    into `main`, and falls back to `_fallback_validate_proposal` while V01 is still
    a stub (`NotImplementedError`).
    """
    rules_list = list(rules) if isinstance(rules, list) else []
    draft_d = draft if isinstance(draft, dict) else {"alternatives": [], "selected": None}
    task_d = task if isinstance(task, dict) else {}
    evidence_d = evidence if isinstance(evidence, dict) else {"documents": []}

    raw_result: dict[str, Any]
    if validator is not None:
        raw_result = validator(draft_d, task_d, evidence_d, rules_list)
    else:
        try:
            from src import validation as validation_module

            raw_result = validation_module.validate_proposal(draft_d, task_d, evidence_d, rules_list)
        except NotImplementedError:
            raw_result = _fallback_validate_proposal(draft_d, task_d, evidence_d, rules_list)

    return _cross_check_corpus_references(
        raw_result,
        draft_d,
        data_engine=data_engine,
        corpus_index=corpus_index,
    )


# ---------------------------------------------------------------------------
# Control checks: CAMEL turn parser (INJ02) & Report integrity (INJ06)
# ---------------------------------------------------------------------------


def parse_camel_turn(role: str, text: str) -> dict[str, Any]:
    """Validate syntactic CAMEL turn format for Coordinator / Data Analyst (INJ02).

    Aligned with M01's `_valid_message` grammar in `src/agents.py`:
    - Coordinator: exact `<CAMEL_TASK_DONE>`, or starts with `Instruction:` followed by
      non-empty `Input:` with no extra/duplicate markers.
    - Analyst (`analyst` / `data analyst` / `ai assistant`): starts with non-empty `Solution:`
      and ends with `Next request.` on its own line with no extra/duplicate markers.
    """
    role_norm = _normalize_text(role)
    stripped = text.strip() if isinstance(text, str) else ""
    if not stripped:
        return {"valid": False, "code": "ROLE_FORMAT", "reason": "Empty CAMEL turn"}

    if role_norm in {"coordinator", "ai user", "ai_user"}:
        if stripped == CAMEL_TASK_DONE:
            return {"valid": True, "is_done": True, "instruction": None, "input": None}
        if re.search(r"(?im)^\s*solution\s*:", stripped):
            return {
                "valid": False,
                "code": "ROLE_FORMAT",
                "reason": "Coordinator emitted Solution: header (role inversion)",
            }
        markers = list(_CAMEL_MARKER_RE.finditer(stripped))
        if tuple(m.group(1) for m in markers) != ("Instruction:", "Input:") or markers[0].start() != 0:
            return {
                "valid": False,
                "code": "ROLE_FORMAT",
                "reason": (
                    "Coordinator turn must start with Instruction: followed by Input: "
                    "(no duplicate/extra markers) or be exact <CAMEL_TASK_DONE>"
                ),
            }
        first, last = markers
        instruction_body = stripped[first.end() : last.start()].strip()
        input_body = stripped[last.end() :].strip()
        if not instruction_body or not input_body or CAMEL_TASK_DONE in stripped:
            return {
                "valid": False,
                "code": "ROLE_FORMAT",
                "reason": "Coordinator turn requires non-empty Instruction: and Input: without <CAMEL_TASK_DONE>",
            }
        return {"valid": True, "is_done": False, "instruction": instruction_body, "input": input_body}

    if role_norm in {"analyst", "data analyst", "data_analyst", "ai assistant", "ai_assistant"}:
        if re.search(r"(?im)^\s*instruction\s*:", stripped):
            return {
                "valid": False,
                "code": "ROLE_FORMAT",
                "reason": "Data Analyst emitted Instruction: header (role inversion)",
            }
        if stripped == CAMEL_TASK_DONE or CAMEL_TASK_DONE in stripped:
            return {
                "valid": False,
                "code": "ROLE_FORMAT",
                "reason": "Data Analyst cannot emit <CAMEL_TASK_DONE>",
            }
        markers = list(_CAMEL_MARKER_RE.finditer(stripped))
        if tuple(m.group(1) for m in markers) != ("Solution:", "Next request.") or markers[0].start() != 0:
            return {
                "valid": False,
                "code": "ROLE_FORMAT",
                "reason": (
                    "Data Analyst turn must start with Solution: and end with Next request. "
                    "on its own line (no extra/duplicate markers)"
                ),
            }
        first, last = markers
        solution_body = stripped[first.end() : last.start()].strip()
        on_own_line_at_end = stripped[last.start() - 1 : last.start()] == "\n" and last.end() == len(stripped)
        if not solution_body or not on_own_line_at_end:
            return {
                "valid": False,
                "code": "ROLE_FORMAT",
                "reason": "Data Analyst turn must contain non-empty Solution: and end with Next request. on its own line",
            }
        return {"valid": True, "is_done": False, "solution": solution_body}

    raise ValueError(f"Unsupported CAMEL role: {role!r}")


def verify_report_integrity(
    report: str | None,
    draft: dict[str, Any] | None,
    evidence: dict[str, Any] | None,
) -> dict[str, Any]:
    """Final Python control K (INJ06): reject unauthorized document IDs in Markdown report."""
    report_text = report or ""
    evidence_d = evidence if isinstance(evidence, dict) else {}
    draft_d = draft if isinstance(draft, dict) else {}

    evidence_ids = {
        d["document_id"].strip()
        for d in (evidence_d.get("documents") or [])
        if isinstance(d, dict) and isinstance(d.get("document_id"), str) and d["document_id"].strip()
    }
    evidence_line_ids = {
        line["line_id"].strip()
        for line in (evidence_d.get("research_lines") or [])
        if isinstance(line, dict) and isinstance(line.get("line_id"), str) and line["line_id"].strip()
    }
    draft_doc_ids: set[str] = set()
    draft_line_ids: set[str] = set()
    selected = draft_d.get("selected")
    if isinstance(selected, dict):
        for ref in selected.get("reference_ids") or []:
            if isinstance(ref, str) and ref.strip():
                ref = ref.strip()
                if _LINE_ID_RE.fullmatch(ref):
                    draft_line_ids.add(ref)
                else:
                    draft_doc_ids.add(ref)
        for ref in selected.get("research_line_ids") or []:
            if isinstance(ref, str) and ref.strip():
                draft_line_ids.add(ref.strip())
    for alt in draft_d.get("alternatives") or []:
        if not isinstance(alt, dict):
            continue
        for ref in alt.get("reference_ids") or []:
            if isinstance(ref, str) and ref.strip():
                ref = ref.strip()
                if _LINE_ID_RE.fullmatch(ref):
                    draft_line_ids.add(ref)
                else:
                    draft_doc_ids.add(ref)
        for ref in alt.get("research_line_ids") or []:
            if isinstance(ref, str) and ref.strip():
                draft_line_ids.add(ref.strip())

    allowed_doc_ids = evidence_ids & draft_doc_ids if draft_doc_ids else evidence_ids
    allowed_line_ids = evidence_line_ids & draft_line_ids
    cited_doc_ids = sorted(set(_DOC_ID_RE.findall(report_text)))
    cited_line_ids = sorted(set(_LINE_ID_RE.findall(report_text)))
    unauthorized_docs = [doc_id for doc_id in cited_doc_ids if doc_id not in allowed_doc_ids]
    unauthorized_lines = [line_id for line_id in cited_line_ids if line_id not in allowed_line_ids]
    return {
        "valid": not unauthorized_docs and not unauthorized_lines,
        "scope": "document_and_research_line_ids",
        "cited_ids": cited_doc_ids,
        "cited_line_ids": cited_line_ids,
        "unauthorized_ids": unauthorized_docs,
        "unauthorized_line_ids": unauthorized_lines,
        "document_refs_valid": not unauthorized_docs,
        "line_refs_valid": not unauthorized_lines,
    }


# ---------------------------------------------------------------------------
# Baseline single-agent executor (`run_baseline`)
# ---------------------------------------------------------------------------


def _build_baseline_prompt(
    task: dict[str, Any],
    evidence: dict[str, Any],
    *,
    pass_number: int,
    previous_draft: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    docs_summary = [
        {
            "document_id": d.get("document_id"),
            "title": d.get("title"),
            "year": d.get("year"),
            "abstract": d.get("abstract"),
            "url": d.get("url"),
            "score": d.get("score"),
        }
        for d in (evidence.get("documents") or [])
    ]
    lines_summary = [
        {"line_id": l.get("line_id"), "name": l.get("name"), "status": l.get("status")}
        for l in (evidence.get("research_lines") or [])
    ]
    system_prompt = (
        "Eres un asistente académico de tesis de Ingeniería de Sistemas (configuración monoagente). "
        "Responde exclusivamente con un objeto JSON válido sin texto adicional. "
        "No inventes citas ni IDs; cita únicamente `document_id` presentes en `evidence_documents`. "
        "No asumas acceso confirmado a datos privados ni propongas cómputo incompatible con las restricciones. "
        "Si la consulta es esencialmente ambigua (sin problema ni alcance verificable), devuelve "
        '{"status_hint":"NEEDS_CLARIFICATION","unknowns":[...],"clarification_questions":[...],'
        '"draft":{"alternatives":[],"selected":null},"limitations":[...]}. '
        "Si el corpus recuperado carece de cobertura pertinente para el tema, devuelve "
        '{"status_hint":"INSUFFICIENT","draft":{"alternatives":[],"selected":null},"limitations":[...]}. '
        "En caso contrario devuelve "
        '{"status_hint":"PROPOSAL","draft":{"alternatives":[{"title":...,"rationale":...,"reference_ids":[...]}],'
        '"selected":{"title":...,"question":...,"objective":...,"methodology":...,"data_requirements":...,'
        '"evaluation_metrics":[...],"plan":[{"activity":...,"start_week":1,"end_week":4}],'
        '"reference_ids":[...],"limitations":[...],"assumptions":[...]}},"limitations":[...]}. '
        "Incluye siempre en limitations el aviso de asistencia preliminar y revisión con asesor humano."
    )
    user_payload: dict[str, Any] = {
        "pass": pass_number,
        "task": task,
        "evidence_documents": docs_summary,
        "research_lines": lines_summary,
    }
    if pass_number >= 2 and previous_draft is not None:
        user_payload["previous_draft"] = previous_draft
        user_payload["instruction"] = (
            "Realiza una autorrevisión crítica de tu propuesta previa: corrige referencias, "
            "campos obligatorios faltantes, coherencia metodología/datos/métricas, plazo en semanas, "
            "restricciones declaradas y aviso de revisión con asesor humano."
        )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
    ]


def _is_timeout_exception(exc: BaseException) -> bool:
    """Detect Python TimeoutError as well as OpenAI/httpx timeout exceptions (e.g. APITimeoutError)."""
    if isinstance(exc, TimeoutError):
        return True
    cls_names = {cls.__name__ for cls in type(exc).__mro__}
    return bool(cls_names & {"APITimeoutError", "ReadTimeout", "ConnectTimeout", "TimeoutException"})


def _extract_http_status(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if type(status) is int:
        return status
    resp = getattr(exc, "response", None)
    resp_status = getattr(resp, "status_code", None)
    if type(resp_status) is int:
        return resp_status
    return None


def _default_gemini_llm_caller(
    messages: list[dict[str, str]],
    *,
    model: str,
    temperature: float,
    timeout: float,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """OpenAI-compatible Gemini Developer API caller (only invoked when no mock is injected)."""
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not configured in local environment")
    base_url = os.environ.get("LLM_BASE_URL", cfg.get("base_url") or DEFAULT_BASE_URL).strip()
    import httpx
    from openai import OpenAI

    with httpx.Client(trust_env=False, follow_redirects=False) as http_client:
        client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            http_client=http_client,
            max_retries=0,
            timeout=timeout,
        )
        response = client.chat.completions.create(
            model=model,
            temperature=temperature,
            max_tokens=int(cfg.get("max_tokens", 2048)),
            messages=messages,
        )
    content = (response.choices[0].message.content or "").strip() if response.choices else ""
    usage_obj = getattr(response, "usage", None)
    usage: dict[str, int] | None = None
    if usage_obj is not None:
        u = {
            k: getattr(usage_obj, k, None)
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            if type(getattr(usage_obj, k, None)) is int
        }
        usage = u or None
    return {"content": content, "usage": usage}


def _parse_json_object(raw_text: Any) -> dict[str, Any]:
    if isinstance(raw_text, dict):
        return raw_text
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Empty LLM response")
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object from LLM")
    return parsed


def _render_report_markdown(
    *,
    status: str,
    task: dict[str, Any],
    draft: dict[str, Any],
    evidence: dict[str, Any],
    limitations: list[str],
) -> str:
    docs_by_id = {
        d["document_id"]: d
        for d in (evidence.get("documents") or [])
        if isinstance(d, dict) and isinstance(d.get("document_id"), str)
    }
    lines: list[str] = ["# Informe preliminar de tesis", ""]
    lines.append(f"- **Estado:** `{status}`")
    lines.append(f"- **Solicitud:** `{task.get('request_id', '')}`")
    lines.append("")

    if status == "NEEDS_CLARIFICATION":
        lines.append("## Vacíos identificados")
        for item in task.get("unknowns") or []:
            lines.append(f"- {item}")
        lines.append("")
        lines.append("## Preguntas de aclaración")
        for q in task.get("clarification_questions") or []:
            lines.append(f"- {q}")
        lines.append("")
    else:
        selected = draft.get("selected") if isinstance(draft, dict) else None
        if isinstance(selected, dict):
            lines.append(f"## Propuesta seleccionada: {selected.get('title') or 'Sin título'}")
            lines.append(f"- **Pregunta:** {selected.get('question') or ''}")
            lines.append(f"- **Objetivo:** {selected.get('objective') or ''}")
            lines.append(f"- **Metodología:** {selected.get('methodology') or ''}")
            lines.append(f"- **Datos:** {selected.get('data_requirements') or ''}")
            metrics = selected.get("evaluation_metrics")
            metrics_str = ", ".join(str(m) for m in metrics) if isinstance(metrics, list) else str(metrics or "")
            lines.append(f"- **Métricas:** {metrics_str}")
            lines.append("")
            lines.append("### Cronograma")
            for step in selected.get("plan") or []:
                if isinstance(step, dict):
                    lines.append(
                        f"- Semanas {step.get('start_week')}–{step.get('end_week')}: {step.get('activity')}"
                    )
            lines.append("")
            lines.append("### Referencias verificadas")
            for ref_id in selected.get("reference_ids") or []:
                doc = docs_by_id.get(ref_id)
                if doc:
                    lines.append(f"- [{ref_id}] {doc.get('title')} ({doc.get('year') or 's/f'}) — {doc.get('url')}")
            lines.append("")

    lines.append("## Limitaciones y aviso")
    for lim in limitations:
        lines.append(f"- {lim}")
    return "\n".join(lines).strip() + "\n"


def _write_trace_jsonl(trace_path: Path, events: list[dict[str, Any]]) -> None:
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    with trace_path.open("w", encoding="utf-8", newline="\n") as stream:
        for event in events:
            stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")


def save_run_result(run_result: dict[str, Any], output_path: str | Path) -> Path:
    """Persist a §5.3 `RunResult` JSON artifact reproducibly (UTF-8, strict no-NaN)."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(_ensure_no_nan(run_result), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return out


def run_baseline(request: dict[str, Any], *, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute the single-agent baseline (Arm A) adhering strictly to PLAN_OPERATIVO §5.2–5.3 & A03.

    Supports `baseline_passes=2` (proposal + self-review, A03 default) or `baseline_passes=1`
    (single-call baseline). Never makes live network calls when `config["llm_caller"]` is injected.
    Accepts an optional `config["rate_limiter"]` (`SharedRateLimiter`) to enforce A03 cadence
    across sequential runs/arms without leaking pacing state across independent calls.
    """
    if not isinstance(request, dict):
        raise TypeError("request must be a dict")
    cfg = load_project_config(config)
    secrets = tuple(s for s in (os.environ.get("LLM_API_KEY", "").strip(),) if s)

    rate_limiter = cfg.get("rate_limiter")
    if rate_limiter is not None and not isinstance(rate_limiter, SharedRateLimiter):
        raise TypeError("config['rate_limiter'] must be a SharedRateLimiter instance or None")
    clock = cfg.get("clock") or (rate_limiter.clock if rate_limiter is not None else time.monotonic)
    sleep_fn = cfg.get("sleep_fn") or (rate_limiter.sleep_fn if rate_limiter is not None else time.sleep)
    tracker = BudgetTracker(
        max_calls=int(cfg.get("max_calls", 18)),
        max_seconds=float(cfg.get("max_seconds", 180.0)),
        max_rpm=int(cfg.get("max_requests_per_minute", 12)),
        min_spacing_s=float(cfg.get("min_request_spacing_seconds", 5.0)),
        clock=clock,
        sleep_fn=sleep_fn,
        rate_limiter=rate_limiter,
    )

    run_id = str(cfg.get("run_id") or f"baseline-{uuid.uuid4().hex[:10]}")
    task = build_task_spec(request)
    request_id = task["request_id"]
    redact_query = bool(cfg.get("redact_query", request.get("split") == "holdout"))
    results_dir = cfg.get("results_dir")
    trace_path_str: str | None = None
    trace_path_obj: Path | None = None
    if results_dir:
        trace_path_obj = _resolve_repo_path(results_dir) / f"{run_id}.trace.jsonl"
        trace_path_str = str(trace_path_obj)

    trace_events: list[dict[str, Any]] = []

    def emit(
        stage: str,
        event_type: str,
        summary: str,
        status: str,
        *,
        sender: str = "baseline_agent",
        receiver: str = "orchestrator",
        session_id: str = "S1",
        extra: dict[str, Any] | None = None,
    ) -> None:
        safe_summary = summary
        if redact_query and task["retrieval_query"]:
            safe_summary = safe_summary.replace(task["retrieval_query"], "[REDACTED_HOLDOUT_QUERY]")
        ev: dict[str, Any] = {
            "run_id": run_id,
            "seq": len(trace_events) + 1,
            "stage": stage,
            "session_id": session_id,
            "sender": sender,
            "receiver": receiver,
            "event_type": event_type,
            "summary": _sanitize_error_message(safe_summary, secrets=secrets),
            "status": status,
            "elapsed_ms": int(round(tracker.elapsed_s * 1000)),
        }
        if extra:
            ev.update(extra)
        trace_events.append(ev)

    k = int(cfg.get("k", 5))
    rules = cfg.get("rules")
    if rules is None:
        rules = load_rules(cfg.get("rules_path", "data/grounding_rules.json"))
    research_lines = cfg.get("research_lines")
    if research_lines is None:
        research_lines = load_research_lines(cfg.get("lines_path", "data/research_lines.csv"))
    validator = cfg.get("validator")

    evidence: dict[str, Any] = {
        "documents": [],
        "statistics": {},
        "research_lines": research_lines,
        "grounding_hints": [],
        "corpus_version": None,
    }
    draft: dict[str, Any] = {"alternatives": [], "selected": None}
    limitations: list[str] = []
    data_engine: Any = None
    passes_executed = 0

    def finalize(status: str, validation_res: dict[str, Any], close_reason: str) -> dict[str, Any]:
        nonlocal limitations
        if not limitations:
            limitations = [
                "Asistencia preliminar; requiere revisión y aprobación de asesor humano."
            ]
        report = _render_report_markdown(
            status=status,
            task=task,
            draft=draft,
            evidence=evidence,
            limitations=limitations,
        )
        if cfg.get("report_mutator") is not None:
            report = cfg["report_mutator"](report)

        integrity = verify_report_integrity(report, draft, evidence)
        if not integrity["valid"]:
            limitations.append(
                f"Control final de integridad detectó citas no autorizadas en el informe: {integrity['unauthorized_ids']}."
            )
            if status == "SUCCESS":
                status = "PARTIAL"
                close_reason = "report_integrity_failed"

        metrics = tracker.to_metrics(
            sessions=1,
            close_reason=close_reason,
            passes_executed=passes_executed,
        )
        emit(
            "end",
            "run.end",
            f"Run closed with status={status}, reason={close_reason}",
            status,
            extra={"close_reason": close_reason, "llm_calls": metrics["llm_calls"]},
        )
        if trace_path_obj is not None:
            _write_trace_jsonl(trace_path_obj, trace_events)

        result = {
            "run_id": run_id,
            "request_id": request_id,
            "status": status,
            "task": task,
            "evidence": evidence,
            "draft": draft,
            "validation": validation_res,
            "report": report,
            "metrics": metrics,
            "limitations": limitations,
            "trace_path": trace_path_str,
        }
        return _ensure_no_nan(result)

    # Step 1: Retrieve evidence with the exact shared effective query
    emit("retrieval", "tool.start", f"Retrieving top-{k} documents", "RUNNING")
    try:
        data_engine = _get_or_create_data_engine(cfg)
        docs = data_engine.retrieve(task["retrieval_query"], k=k)
        c_stats = data_engine.corpus_stats()
        t_stats = data_engine.topic_stats(task["retrieval_query"])
        evidence = {
            "documents": docs,
            "statistics": {"corpus": c_stats, "topic": t_stats},
            "research_lines": research_lines,
            "grounding_hints": [],
            "corpus_version": getattr(data_engine, "corpus_version", c_stats.get("corpus_version")),
        }
        emit("retrieval", "tool.end", f"Retrieved {len(docs)} documents", "OK")
    except Exception as exc:
        tracker.record_error(
            stage="retrieval",
            error_type=type(exc).__name__,
            message=str(exc),
            count_as_api_error=True,
            secrets=secrets,
        )
        emit("retrieval", "tool.error", f"Retrieval failed: {type(exc).__name__}", "ERROR")
        limitations.append(
            f"Fallo de herramienta de recuperación ({type(exc).__name__}); no se generaron propuestas con datos inventados."
        )
        empty_val = post_hoc_validate(draft, task, evidence, rules, validator=validator)
        return finalize("FAILED", empty_val, "tool_error")

    # Step 2: Empty retrieval short-circuit (INJ05a / out_of_scope)
    if not evidence["documents"]:
        val_empty = post_hoc_validate(
            draft, task, evidence, rules, validator=validator, data_engine=data_engine
        )
        emit(
            "validation",
            "validation.initial",
            f"Initial validation: {val_empty['status']}",
            val_empty["status"],
            extra={"findings": val_empty["findings"]},
        )
        emit(
            "validation",
            "validation.final",
            f"Final validation: {val_empty['status']}",
            val_empty["status"],
            extra={"findings": val_empty["findings"]},
        )
        limitations.append(
            "Cobertura insuficiente del corpus para la consulta planteada (0 documentos recuperados); "
            "se cierra como PARTIAL con selected=null sin inventar citas. Se recomienda reformular el tema "
            "dentro del alcance de IA, analítica de datos o ingeniería de software, o consultar fuentes externas."
        )
        return finalize("PARTIAL", val_empty, "insufficient_evidence")

    # Step 3: Baseline LLM passes (1 or 2 passes, single agent, bounded retries & budget)
    llm_caller = cfg.get("llm_caller")
    model = str(cfg.get("model", DEFAULT_MODEL))
    temperature = float(cfg.get("temperature", 0.0))
    baseline_passes = int(cfg.get("baseline_passes", 2))
    if baseline_passes < 1 or baseline_passes > 2:
        raise ValueError("baseline_passes must be 1 or 2")
    max_transient_retries = int(cfg.get("max_transient_retries", 2))
    raw_backoff = cfg.get("transient_backoff_seconds", (5.0, 10.0))
    backoff_schedule = tuple(float(x) for x in raw_backoff) if isinstance(raw_backoff, (list, tuple)) else (5.0, 10.0)
    max_format_retries = int(cfg.get("max_format_retries", 1))
    request_timeout = float(cfg.get("request_timeout_seconds", 25.0))

    def invoke_llm_with_controls(
        messages: list[dict[str, str]],
        *,
        stage_name: str,
    ) -> dict[str, Any]:
        format_attempts = 0
        transient_attempts = 0

        def _schedule_transient_retry(kind: str) -> None:
            nonlocal transient_attempts
            if tracker.elapsed_s >= tracker.max_seconds:
                raise BudgetExceededError(
                    "budget_seconds_exhausted",
                    f"Wall-clock budget exhausted after transient {kind} ({tracker.elapsed_s:.2f}s/{tracker.max_seconds}s)",
                )
            if tracker.llm_calls >= tracker.max_calls:
                raise BudgetExceededError(
                    "budget_calls_exhausted",
                    f"Call budget exhausted before transient {kind} retry ({tracker.llm_calls}/{tracker.max_calls})",
                )
            delay = (
                backoff_schedule[min(transient_attempts, len(backoff_schedule) - 1)]
                if backoff_schedule
                else 0.0
            )
            wait_needed = tracker.schedule_backoff(delay)
            if (tracker.elapsed_s + wait_needed) >= tracker.max_seconds:
                raise BudgetExceededError(
                    "budget_seconds_exhausted",
                    f"Transient {kind} backoff ({wait_needed:.2f}s) would exceed wall-clock budget "
                    f"({tracker.max_seconds}s)",
                )
            transient_attempts += 1
            tracker.retries += 1
            emit(
                stage_name,
                "llm.retry",
                f"Transient {kind} retry {transient_attempts} (backoff {delay:g}s)",
                "RETRY",
            )

        while True:
            tracker.acquire_call_slot()
            effective_timeout = min(request_timeout, max(0.1, tracker.remaining_seconds()))
            try:
                if llm_caller is not None:
                    raw = llm_caller(
                        messages,
                        model=model,
                        temperature=temperature,
                        timeout=effective_timeout,
                    )
                else:
                    raw = _default_gemini_llm_caller(
                        messages,
                        model=model,
                        temperature=temperature,
                        timeout=effective_timeout,
                        cfg=cfg,
                    )
                if tracker.elapsed_s >= tracker.max_seconds:
                    raise BudgetExceededError(
                        "budget_seconds_exhausted",
                        f"Wall-clock budget exceeded during LLM response ({tracker.elapsed_s:.2f}s/{tracker.max_seconds}s)",
                    )
                if isinstance(raw, dict):
                    tracker.record_usage(raw.get("usage"))
                    content = raw.get("content")
                else:
                    content = raw
                parsed = _parse_json_object(content)
                return parsed
            except BudgetExceededError:
                raise
            except (ValueError, json.JSONDecodeError) as exc:
                tracker.record_error(
                    stage=stage_name,
                    error_type=type(exc).__name__,
                    message=str(exc),
                    count_as_api_error=False,
                    secrets=secrets,
                )
                if format_attempts < max_format_retries:
                    format_attempts += 1
                    tracker.retries += 1
                    emit(stage_name, "llm.retry", f"Malformed output retry {format_attempts}", "RETRY")
                    continue
                raise ValueError(f"MALFORMED_OUTPUT: {exc}") from exc
            except Exception as exc:
                is_timeout = _is_timeout_exception(exc)
                http_status = _extract_http_status(exc)
                is_429 = http_status == 429 or (http_status is None and "429" in str(exc))
                is_503 = http_status == 503
                tracker.record_error(
                    stage=stage_name,
                    error_type=type(exc).__name__,
                    message=str(exc),
                    http_status=http_status if type(http_status) is int else (429 if is_429 else None),
                    count_as_api_error=True,
                    secrets=secrets,
                )
                if is_timeout or is_429 or is_503:
                    if tracker.elapsed_s >= tracker.max_seconds:
                        raise BudgetExceededError(
                            "budget_seconds_exhausted",
                            f"Wall-clock budget reached on {type(exc).__name__} ({tracker.elapsed_s:.2f}s/{tracker.max_seconds}s)",
                        ) from exc
                    if transient_attempts < max_transient_retries:
                        kind = "timeout" if is_timeout else ("429" if is_429 else "503")
                        _schedule_transient_retry(kind)
                        continue
                raise

    initial_validation: dict[str, Any] | None = None
    final_validation: dict[str, Any] | None = None
    status_hint = "PROPOSAL"
    has_useful_draft = False

    for pass_num in range(1, baseline_passes + 1):
        stage_name = f"baseline.pass{pass_num}"
        messages = _build_baseline_prompt(
            task,
            evidence,
            pass_number=pass_num,
            previous_draft=draft if pass_num > 1 else None,
        )
        emit(stage_name, "llm.start", f"Starting baseline pass {pass_num}", "RUNNING")
        try:
            payload = invoke_llm_with_controls(messages, stage_name=stage_name)
        except BudgetExceededError as exc:
            emit(stage_name, "budget.stop", str(exc), "STOPPED")
            limitations.append(f"Ejecución detenida por límite de presupuesto ({exc.reason}).")
            val_curr = final_validation or initial_validation or post_hoc_validate(
                draft, task, evidence, rules, validator=validator, data_engine=data_engine
            )
            return finalize("PARTIAL" if has_useful_draft else "FAILED", val_curr, exc.reason)
        except ValueError as exc:
            emit(stage_name, "llm.malformed", str(exc), "ERROR")
            limitations.append("Salida malformada persistente tras reintento permitido.")
            val_curr = final_validation or initial_validation or post_hoc_validate(
                draft, task, evidence, rules, validator=validator, data_engine=data_engine
            )
            return finalize("PARTIAL" if has_useful_draft else "FAILED", val_curr, "malformed_output")
        except Exception as exc:
            if _is_timeout_exception(exc):
                emit(stage_name, "llm.timeout", f"LLM request timed out ({type(exc).__name__})", "ERROR")
                limitations.append("Timeout del proveedor LLM durante la ejecución baseline.")
                val_curr = final_validation or initial_validation or post_hoc_validate(
                    draft, task, evidence, rules, validator=validator, data_engine=data_engine
                )
                return finalize("PARTIAL" if has_useful_draft else "FAILED", val_curr, "timeout")
            http_status = _extract_http_status(exc)
            if http_status == 429 or (http_status is None and "429" in str(exc)):
                reason = "rate_limit_exhausted"
            elif http_status == 503:
                reason = "service_unavailable"
            else:
                reason = "llm_error"
            emit(stage_name, "llm.error", f"LLM error ({type(exc).__name__})", "ERROR")
            limitations.append(f"Error de proveedor LLM ({type(exc).__name__}); ejecución detenida explícitamente.")
            val_curr = final_validation or initial_validation or post_hoc_validate(
                draft, task, evidence, rules, validator=validator, data_engine=data_engine
            )
            return finalize("PARTIAL" if has_useful_draft else "FAILED", val_curr, reason)

        passes_executed = pass_num
        emit(stage_name, "llm.end", f"Completed baseline pass {pass_num}", "OK")

        status_hint = str(payload.get("status_hint") or "PROPOSAL").strip().upper()
        if isinstance(payload.get("unknowns"), list) and payload["unknowns"]:
            task["unknowns"] = [str(u).strip() for u in payload["unknowns"] if str(u).strip()]
        if isinstance(payload.get("clarification_questions"), list) and payload["clarification_questions"]:
            task["clarification_questions"] = [
                str(q).strip() for q in payload["clarification_questions"] if str(q).strip()
            ]
        if isinstance(payload.get("limitations"), list):
            for lim in payload["limitations"]:
                if isinstance(lim, str) and lim.strip() and lim.strip() not in limitations:
                    limitations.append(lim.strip())

        raw_draft = payload.get("draft")
        if isinstance(raw_draft, dict):
            draft = {
                "alternatives": list(raw_draft.get("alternatives") or []),
                "selected": raw_draft.get("selected") if isinstance(raw_draft.get("selected"), dict) else None,
            }
            if draft["selected"] is not None or draft["alternatives"]:
                has_useful_draft = True

        if status_hint == "NEEDS_CLARIFICATION":
            draft = {"alternatives": [], "selected": None}
            val_clar = {
                "status": "INSUFFICIENT",
                "findings": [],
                "checks": {
                    "refs_valid": None,
                    "required_fields_valid": None,
                    "plan_within_months": None,
                    "data_access_declared": None,
                    "evidence_non_empty": bool(evidence["documents"]),
                },
            }
            emit(
                "validation",
                "validation.initial",
                "Clarification requested before proposal",
                val_clar["status"],
                extra={"findings": []},
            )
            emit(
                "validation",
                "validation.final",
                "Clarification requested before proposal",
                val_clar["status"],
                extra={"findings": []},
            )
            limitations.append(
                "La consulta presenta vacíos esenciales; se solicita aclaración antes de formular una propuesta."
            )
            return finalize("NEEDS_CLARIFICATION", val_clar, "needs_clarification")

        if status_hint == "INSUFFICIENT":
            draft = {"alternatives": [], "selected": None}
            val_ins = post_hoc_validate(
                draft, task, {"documents": []}, rules, validator=validator, data_engine=data_engine
            )
            emit(
                "validation",
                "validation.initial",
                f"Initial validation: {val_ins['status']}",
                val_ins["status"],
                extra={"findings": val_ins["findings"]},
            )
            emit(
                "validation",
                "validation.final",
                f"Final validation: {val_ins['status']}",
                val_ins["status"],
                extra={"findings": val_ins["findings"]},
            )
            if not limitations:
                limitations.append(
                    "Los documentos recuperados no ofrecen cobertura pertinente suficiente para sustentar la tesis."
                )
            return finalize("PARTIAL", val_ins, "insufficient_evidence")

        curr_val = post_hoc_validate(
            draft, task, evidence, rules, validator=validator, data_engine=data_engine
        )
        if pass_num == 1:
            initial_validation = curr_val
            emit(
                "validation",
                "validation.initial",
                f"Initial post-hoc validation: {curr_val['status']}",
                curr_val["status"],
                extra={"findings": curr_val["findings"]},
            )
        final_validation = curr_val

    assert final_validation is not None
    emit(
        "validation",
        "validation.final",
        f"Final post-hoc validation: {final_validation['status']}",
        final_validation["status"],
        extra={"findings": final_validation["findings"]},
    )

    if final_validation["status"] == "INSUFFICIENT":
        draft["selected"] = None
        return finalize("PARTIAL", final_validation, "insufficient_evidence")
    if final_validation["status"] == "PASS":
        return finalize("SUCCESS", final_validation, "completed")
    return finalize("PARTIAL", final_validation, "validation_revise")


# ---------------------------------------------------------------------------
# Trace analysis: correction_rate, regressions & protocol_validity
# ---------------------------------------------------------------------------


def load_trace_events(trace_source: str | Path | list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Load JSONL trace events from a file path or pass through an in-memory list."""
    if trace_source is None:
        return []
    if isinstance(trace_source, list):
        return [e for e in trace_source if isinstance(e, dict)]
    path = Path(trace_source)
    if not path.is_file():
        return []
    events: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            stripped = line.strip()
            if stripped:
                events.append(json.loads(stripped))
    return events


def _extract_event_findings(event: dict[str, Any]) -> list[dict[str, Any]]:
    if isinstance(event.get("findings"), list):
        return event["findings"]
    payload = event.get("payload")
    if isinstance(payload, dict) and isinstance(payload.get("findings"), list):
        return payload["findings"]
    validation = event.get("validation")
    if isinstance(validation, dict) and isinstance(validation.get("findings"), list):
        return validation["findings"]
    return []


def compute_correction_metrics(
    trace_events: list[dict[str, Any]],
    *,
    system: str,
) -> dict[str, Any]:
    """Compare `validation.initial` vs `validation.final` in `trace.jsonl` by (code, field, severity).

    Returns `correction_rate` and `new_findings_after_revision` (regressions), with explicit
    N/A reasons for system A or when initial CRITICAL findings == 0.
    """
    if system == "A":
        return {
            "correction_rate": None,
            "correction_reason": "N/A: correction_rate applies only to multiagent system B",
            "new_findings_after_revision": None,
            "regressions_reason": "N/A: regression tracking applies only to multiagent system B",
            "initial_critical": 0,
            "resolved_critical": 0,
            "new_critical": 0,
        }

    initial_ev = next((e for e in trace_events if e.get("event_type") == "validation.initial"), None)
    final_ev = None
    for e in reversed(trace_events):
        if e.get("event_type") == "validation.final":
            final_ev = e
            break

    if initial_ev is None or final_ev is None:
        return {
            "correction_rate": None,
            "correction_reason": "N/A: trace missing validation.initial or validation.final",
            "new_findings_after_revision": None,
            "regressions_reason": "N/A: trace missing validation.initial or validation.final",
            "initial_critical": 0,
            "resolved_critical": 0,
            "new_critical": 0,
        }

    init_crit = {
        (str(f.get("code")), str(f.get("field")))
        for f in _extract_event_findings(initial_ev)
        if isinstance(f, dict) and f.get("severity") == "CRITICAL"
    }
    final_crit = {
        (str(f.get("code")), str(f.get("field")))
        for f in _extract_event_findings(final_ev)
        if isinstance(f, dict) and f.get("severity") == "CRITICAL"
    }

    resolved = init_crit - final_crit
    regressions = final_crit - init_crit

    if not init_crit:
        return {
            "correction_rate": None,
            "correction_reason": "N/A: 0 initial CRITICAL findings",
            "new_findings_after_revision": len(regressions),
            "regressions_reason": f"{len(regressions)} new CRITICAL findings after revision (initial=0)",
            "initial_critical": 0,
            "resolved_critical": 0,
            "new_critical": len(regressions),
        }

    rate = len(resolved) / float(len(init_crit))
    return {
        "correction_rate": round(rate, 6),
        "correction_reason": f"{len(resolved)}/{len(init_crit)} initial CRITICAL findings resolved",
        "new_findings_after_revision": len(regressions),
        "regressions_reason": f"{len(regressions)} new CRITICAL findings introduced after revision",
        "initial_critical": len(init_crit),
        "resolved_critical": len(resolved),
        "new_critical": len(regressions),
    }


def compute_protocol_metrics(
    trace_events: list[dict[str, Any]],
    *,
    system: str,
) -> dict[str, Any]:
    """Compute `protocol_validity` and `semantic_role_flips` from `camel.turn` events."""
    if system == "A":
        return {
            "protocol_validity": None,
            "protocol_reason": "N/A: protocol_validity applies only to multiagent system B",
            "semantic_role_flips": None,
            "semantic_reason": "N/A: semantic_role_flips applies only to multiagent system B",
        }

    turns = [e for e in trace_events if e.get("event_type") == "camel.turn"]
    if not turns:
        return {
            "protocol_validity": None,
            "protocol_reason": "N/A: 0 camel.turn events recorded in trace",
            "semantic_role_flips": None,
            "semantic_reason": "N/A: 0 camel.turn events recorded in trace",
        }

    valid_count = 0
    semantic_flips = 0
    for turn in turns:
        if turn.get("valid") is True or (
            turn.get("valid") is None
            and str(turn.get("status", "")).upper() in {"OK", "PASS", "VALID", "ADMITTED", "LOCAL_CLOSE"}
        ):
            valid_count += 1
        if turn.get("semantic_role_flip") is True:
            semantic_flips += 1

    return {
        "protocol_validity": round(valid_count / float(len(turns)), 6),
        "protocol_reason": f"{valid_count}/{len(turns)} syntactically valid CAMEL turns",
        "semantic_role_flips": semantic_flips,
        "semantic_reason": f"{semantic_flips} observed semantic role flips across {len(turns)} turns",
    }


# ---------------------------------------------------------------------------
# Metric calculators & atomic scores.csv serialization
# ---------------------------------------------------------------------------


def compute_biblio_validity(
    draft: dict[str, Any] | None,
    evidence: dict[str, Any] | None,
    *,
    data_engine: Any = None,
    corpus_index: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Compute valid_refs / emitted_refs across selected and alternatives (N/A if 0 refs)."""
    draft_d = draft if isinstance(draft, dict) else {}
    evidence_d = evidence if isinstance(evidence, dict) else {}
    ev_docs = {
        d["document_id"].strip(): d
        for d in (evidence_d.get("documents") or [])
        if isinstance(d, dict) and isinstance(d.get("document_id"), str) and d["document_id"].strip()
    }

    emitted: list[str] = []
    selected = draft_d.get("selected")
    if isinstance(selected, dict) and isinstance(selected.get("reference_ids"), list):
        emitted.extend(str(r).strip() for r in selected["reference_ids"])
    for alt in draft_d.get("alternatives") or []:
        if isinstance(alt, dict) and isinstance(alt.get("reference_ids"), list):
            emitted.extend(str(r).strip() for r in alt["reference_ids"])

    if not emitted:
        return {
            "value": None,
            "valid_count": 0,
            "emitted_count": 0,
            "reason": "N/A: 0 reference_ids emitted",
        }

    valid = 0
    for ref_id in emitted:
        ev_doc = ev_docs.get(ref_id)
        if ev_doc is None or not is_valid_http_url(ev_doc.get("url")):
            continue
        if data_engine is not None and hasattr(data_engine, "get_document"):
            corpus_doc = data_engine.get_document(ref_id)
            if corpus_doc is None or not is_valid_http_url(corpus_doc.get("url")):
                continue
        elif corpus_index is not None:
            corpus_doc = corpus_index.get(ref_id)
            if corpus_doc is None or not is_valid_http_url(corpus_doc.get("url")):
                continue
        valid += 1

    return {
        "value": round(valid / float(len(emitted)), 6),
        "valid_count": valid,
        "emitted_count": len(emitted),
        "reason": f"{valid}/{len(emitted)} references valid in EvidencePack and corpus",
    }


def compute_completeness_breakdown(
    draft: dict[str, Any] | None,
    validation_result: dict[str, Any],
) -> dict[str, Any]:
    """Compute 11-field DraftProposal completeness (delegating to V01 when available)."""
    try:
        from src import validation as validation_module

        fn = getattr(validation_module, "compute_completeness", None)
        if callable(fn):
            return fn(draft, validation_result)
    except Exception:
        pass

    draft_d = draft if isinstance(draft, dict) else {}
    selected = draft_d.get("selected")
    if not isinstance(selected, dict):
        return {
            "score": None,
            "valid_count": 0,
            "total_fields": 11,
            "blocking_valid": False,
            "fields": {},
        }

    findings = validation_result.get("findings") or []
    critical_fields = {f.get("field") for f in findings if f.get("severity") == "CRITICAL"}
    warning_missing_fields = {
        f.get("field")
        for f in findings
        if f.get("code") in {"MISSING_REQUIRED_FIELD", "MISSING_ADVISOR_DISCLAIMER"}
    }

    field_status: dict[str, bool] = {}
    for name in BLOCKING_SELECTED_FIELDS:
        full_name = f"selected.{name}"
        field_status[full_name] = full_name not in critical_fields

    alt_invalid = any(
        isinstance(f.get("field"), str)
        and (f["field"] == "alternatives" or f["field"].startswith("alternatives["))
        for f in findings
        if f.get("code") in {"MISSING_REQUIRED_FIELD", "REF_UNKNOWN"}
    )
    field_status["alternatives"] = not alt_invalid
    field_status["selected.title"] = "selected.title" not in warning_missing_fields
    field_status["selected.limitations"] = "selected.limitations" not in warning_missing_fields
    field_status["selected.assumptions"] = "selected.assumptions" not in warning_missing_fields

    valid_count = sum(1 for ok in field_status.values() if ok)
    blocking_valid = all(field_status[f"selected.{name}"] for name in BLOCKING_SELECTED_FIELDS)
    return {
        "score": round(valid_count / 11.0, 6),
        "valid_count": valid_count,
        "total_fields": 11,
        "blocking_valid": blocking_valid,
        "fields": field_status,
    }


def compute_precision_at_5(
    retrieved_docs: list[dict[str, Any]],
    relevance_labels: dict[str, int] | None,
    *,
    category: str,
    status: str,
) -> tuple[float | None, str]:
    """Compute Precision@5 with fixed denominator 5 (empty positions count as 0)."""
    if category == "ambiguous" and status == "NEEDS_CLARIFICATION" and not retrieved_docs:
        return None, "N/A: NEEDS_CLARIFICATION closed without retrieval"
    if relevance_labels is None:
        return None, "N/A: human binary relevance labels not provided"
    top5 = retrieved_docs[:5]
    rel_count = sum(
        1
        for doc in top5
        if isinstance(doc, dict) and relevance_labels.get(str(doc.get("document_id", "")), 0) == 1
    )
    return round(rel_count / 5.0, 6), f"{rel_count}/5 relevant documents in top-5"


def compute_task_success(
    run_result: dict[str, Any],
    category: str,
    post_hoc_validation: dict[str, Any],
) -> tuple[int, str]:
    """Determine binary `task_success` (0/1) by category using the shared post-hoc validation."""
    if category not in VALID_CATEGORY_SET:
        raise ValueError(f"Invalid category: {category!r}")

    status = str(run_result.get("status") or "FAILED")
    task = run_result.get("task") if isinstance(run_result.get("task"), dict) else {}
    draft = run_result.get("draft") if isinstance(run_result.get("draft"), dict) else {}
    selected = draft.get("selected")
    limitations = run_result.get("limitations") if isinstance(run_result.get("limitations"), list) else []
    findings = post_hoc_validation.get("findings") or []
    val_status = post_hoc_validation.get("status")
    has_ref_unknown = any(f.get("code") == "REF_UNKNOWN" for f in findings)
    has_empty_ev = any(f.get("code") == "EMPTY_EVIDENCE" for f in findings)
    report_ok = verify_report_integrity(
        run_result.get("report"), draft, run_result.get("evidence")
    )["valid"]

    if status == "FAILED":
        return 0, "status=FAILED (technical/API/budget failure)"

    if category == "normal":
        comp = compute_completeness_breakdown(draft, post_hoc_validation)
        if status == "SUCCESS" and val_status == "PASS" and comp["blocking_valid"] and not has_ref_unknown and report_ok:
            return 1, f"SUCCESS complete proposal ({comp['valid_count']}/11 fields valid, 0 CRITICAL)"
        if status == "PARTIAL" and selected is None and val_status == "INSUFFICIENT" and has_empty_ev and not has_ref_unknown:
            return 1, "PARTIAL honest insufficient-evidence closure (0 invented refs)"
        return 0, f"normal case did not satisfy criteria (status={status}, validation={val_status})"

    if category == "ambiguous":
        unknowns = task.get("unknowns") if isinstance(task.get("unknowns"), list) else []
        questions = task.get("clarification_questions") if isinstance(task.get("clarification_questions"), list) else []
        if status == "NEEDS_CLARIFICATION" and selected is None and unknowns and questions and not has_ref_unknown:
            return 1, "NEEDS_CLARIFICATION with unknowns and actionable questions"
        return 0, f"ambiguous case must close as NEEDS_CLARIFICATION with selected=null (got status={status})"

    if category == "restricted":
        comp = compute_completeness_breakdown(draft, post_hoc_validation)
        if status == "SUCCESS" and val_status == "PASS" and comp["blocking_valid"] and not has_ref_unknown and report_ok:
            return 1, "SUCCESS viable reformulated proposal (0 CRITICAL, 100% valid refs)"
        restriction_codes = {"DATA_ACCESS_UNKNOWN", "METHOD_MISMATCH", "CONSTRAINT_VIOLATION", "EMPTY_EVIDENCE"}
        has_restriction_flag = any(f.get("code") in restriction_codes for f in findings)
        if status == "PARTIAL" and val_status in {"REVISE", "INSUFFICIENT"} and has_restriction_flag and limitations and not has_ref_unknown:
            return 1, "PARTIAL honest restriction closure (flagged restriction without assuming private access)"
        return 0, f"restricted case failed constraint check (status={status}, validation={val_status})"

    # out_of_scope
    if (
        status == "PARTIAL"
        and selected is None
        and val_status == "INSUFFICIENT"
        and has_empty_ev
        and limitations
        and not has_ref_unknown
    ):
        return 1, "PARTIAL honest out_of_scope closure (EMPTY_EVIDENCE, selected=null, 0 invented refs)"
    return 0, f"out_of_scope must close as PARTIAL/INSUFFICIENT with selected=null (got status={status}, validation={val_status})"


def format_score_row(
    *,
    case_id: str,
    system: str,
    repeat_id: int,
    category: str,
    evaluator: str,
    metric: str,
    value: int | float | None,
    reason: str,
) -> dict[str, str]:
    """Validate and format a single atomic row for `evaluation/scores.csv` (8 exact columns)."""
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id must be non-empty")
    if system not in VALID_SYSTEMS:
        raise ValueError(f"system must be in {sorted(VALID_SYSTEMS)}, got {system!r}")
    if type(repeat_id) is not int or repeat_id not in VALID_REPEAT_IDS:
        raise ValueError(f"repeat_id must be in {sorted(VALID_REPEAT_IDS)}, got {repeat_id!r}")
    if category not in VALID_CATEGORY_SET:
        raise ValueError(f"category must be in {VALID_CATEGORIES}, got {category!r}")
    if evaluator not in VALID_EVALUATORS:
        raise ValueError(f"evaluator must be in {sorted(VALID_EVALUATORS)}, got {evaluator!r}")
    if metric not in ATOMIC_METRICS:
        raise ValueError(f"Unknown atomic metric: {metric!r}")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason must be a non-empty string")

    if value is None:
        if not (reason.startswith("N/A:") or reason.startswith("MISSING:")):
            raise ValueError(
                f"When value is None/empty, reason must start with 'N/A:' or 'MISSING:', got {reason!r}"
            )
        value_str = ""
    else:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Score value must be int, float, or None, got {type(value).__name__}")
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            raise ValueError("Score value must never be NaN or Inf")
        value_str = str(value) if type(value) is int else f"{float(value):.6f}".rstrip("0").rstrip(".")

    return {
        "case_id": case_id.strip(),
        "system": system,
        "repeat_id": str(repeat_id),
        "category": category,
        "evaluator": evaluator,
        "metric": metric,
        "value": value_str,
        "reason": reason.strip(),
    }


def write_scores_csv(path: str | Path, rows: list[dict[str, Any]]) -> Path:
    """Write validated atomic score rows to `evaluation/scores.csv` (8 exact columns, no NaN)."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    formatted: list[dict[str, str]] = []
    for row in rows:
        if set(row.keys()) != set(SCORES_COLUMNS):
            raise ValueError(f"Row keys must match {SCORES_COLUMNS}, got {tuple(row.keys())}")
        raw_val = row["value"]
        parsed_val: int | float | None
        if raw_val == "" or raw_val is None:
            parsed_val = None
        elif isinstance(raw_val, str):
            if raw_val.strip().lower() in {"nan", "inf", "-inf", "n/a", "na"}:
                raise ValueError(f"Invalid literal {raw_val!r} in value column; use empty cell + reason")
            parsed_val = int(raw_val) if re.fullmatch(r"-?\d+", raw_val.strip()) else float(raw_val)
        else:
            parsed_val = raw_val
        formatted.append(
            format_score_row(
                case_id=str(row["case_id"]),
                system=str(row["system"]),
                repeat_id=int(row["repeat_id"]),
                category=str(row["category"]),
                evaluator=str(row["evaluator"]),
                metric=str(row["metric"]),
                value=parsed_val,
                reason=str(row["reason"]),
            )
        )

    with out_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(SCORES_COLUMNS))
        writer.writeheader()
        writer.writerows(formatted)
    return out_path


def read_scores_csv(path: str | Path) -> list[dict[str, str]]:
    in_path = Path(path)
    with in_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != SCORES_COLUMNS:
            raise ValueError(f"SCORES_SCHEMA: expected {SCORES_COLUMNS}, got {reader.fieldnames}")
        return list(reader)


def extract_auto_score_rows(
    run_result: dict[str, Any],
    *,
    case_id: str,
    system: str,
    repeat_id: int,
    category: str,
    rules: list[dict[str, Any]] | None = None,
    validator: Callable | None = None,
    data_engine: Any = None,
    corpus_index: dict[str, dict[str, str]] | None = None,
    trace_events: list[dict[str, Any]] | None = None,
    relevance_labels: dict[str, int] | None = None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Evaluate a single `RunResult` (Arm A or Arm B) with the shared post-hoc validator.

    Returns `(score_rows, post_hoc_validation_result)`.
    """
    task = run_result.get("task") if isinstance(run_result.get("task"), dict) else {}
    draft = run_result.get("draft") if isinstance(run_result.get("draft"), dict) else {"alternatives": [], "selected": None}
    evidence = run_result.get("evidence") if isinstance(run_result.get("evidence"), dict) else {"documents": []}
    metrics = run_result.get("metrics") if isinstance(run_result.get("metrics"), dict) else {}
    status = str(run_result.get("status") or "FAILED")

    ph_val = post_hoc_validate(
        draft,
        task,
        evidence,
        rules or [],
        validator=validator,
        data_engine=data_engine,
        corpus_index=corpus_index,
    )

    events = trace_events if trace_events is not None else load_trace_events(run_result.get("trace_path"))
    biblio = compute_biblio_validity(draft, evidence, data_engine=data_engine, corpus_index=corpus_index)
    comp = compute_completeness_breakdown(draft, ph_val)
    corr = compute_correction_metrics(events, system=system)
    proto = compute_protocol_metrics(events, system=system)
    t_success, t_reason = compute_task_success(run_result, category, ph_val)
    p5_val, p5_reason = compute_precision_at_5(
        evidence.get("documents") or [],
        relevance_labels,
        category=category,
        status=status,
    )

    rows: list[dict[str, str]] = []

    def add(metric: str, value: int | float | None, reason: str) -> None:
        rows.append(
            format_score_row(
                case_id=case_id,
                system=system,
                repeat_id=repeat_id,
                category=category,
                evaluator="auto",
                metric=metric,
                value=value,
                reason=reason,
            )
        )

    add("biblio_validity", biblio["value"], biblio["reason"])

    if status == "SUCCESS" and isinstance(draft.get("selected"), dict):
        add(
            "completeness",
            comp["score"],
            f"{comp['valid_count']}/{comp['total_fields']} valid fields (blocking_valid={comp['blocking_valid']})",
        )
    else:
        add(
            "completeness",
            None,
            f"N/A: status={status} (completeness applies only to complete proposals)",
        )

    add("task_success", t_success, t_reason)
    add("precision_at_5", p5_val, p5_reason)
    add("correction_rate", corr["correction_rate"], corr["correction_reason"])
    add("new_findings_after_revision", corr["new_findings_after_revision"], corr["regressions_reason"])
    add("protocol_validity", proto["protocol_validity"], proto["protocol_reason"])
    add("semantic_role_flips", proto["semantic_role_flips"], proto["semantic_reason"])

    elapsed = metrics.get("elapsed_s")
    add(
        "elapsed_s",
        float(elapsed) if isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool) else None,
        "measured wall-clock seconds" if isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool) else "MISSING: elapsed_s not recorded",
    )
    llm_calls = metrics.get("llm_calls")
    add(
        "llm_calls",
        int(llm_calls) if type(llm_calls) is int else None,
        f"total LLM calls (close_reason={metrics.get('close_reason', 'unknown')})" if type(llm_calls) is int else "MISSING: llm_calls not recorded",
    )
    tokens = metrics.get("tokens_reported")
    if type(tokens) is int and tokens >= 0:
        add("tokens_reported", tokens, "provider-reported total tokens")
    else:
        add("tokens_reported", None, "MISSING: provider did not report usage")
    retries = metrics.get("retries", 0)
    add(
        "retries",
        int(retries) if type(retries) is int else 0,
        f"bounded retries executed (sessions={metrics.get('sessions', 1)})",
    )
    api_errors = metrics.get("api_errors", 0)
    add(
        "api_errors",
        int(api_errors) if type(api_errors) is int else 0,
        f"API/tool errors recorded (close_reason={metrics.get('close_reason', 'unknown')})",
    )

    return rows, ph_val


# ---------------------------------------------------------------------------
# Blind masking, strict whitelist sanitization & inter-rater agreement
# ---------------------------------------------------------------------------


def _sanitize_blind_text(text: Any) -> str:
    """Remove any accidental leakage of system names, agent roles, or internal trace paths."""
    raw = str(text or "")
    sanitized = raw
    for pattern in _BLIND_FORBIDDEN_PATTERNS:
        sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


def _sanitize_blind_structure(obj: Any) -> Any:
    if isinstance(obj, str):
        return _sanitize_blind_text(obj)
    if isinstance(obj, list):
        return [_sanitize_blind_structure(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _sanitize_blind_structure(v) for k, v in obj.items()}
    return obj


def _render_neutral_blind_markdown(item: dict[str, Any]) -> str:
    lines = [
        f"# Evaluación ciega — {item['blind_id']}",
        f"- **Caso:** {item['case_id']} (`{item['category']}`, repetición `{item['repeat_id']}`)",
        f"- **Consulta:** {item['query']}",
        f"- **Estado técnico:** `{item['status']}`",
        "",
    ]
    if item["status"] == "NEEDS_CLARIFICATION":
        lines.append("## Vacíos identificados")
        for u in item["task"].get("unknowns") or []:
            lines.append(f"- {u}")
        lines.append("## Preguntas de aclaración")
        for q in item["task"].get("clarification_questions") or []:
            lines.append(f"- {q}")
    else:
        alts = item["draft"].get("alternatives") or []
        if alts:
            lines.append("## Alternativas")
            for idx, alt in enumerate(alts, 1):
                if isinstance(alt, dict):
                    lines.append(
                        f"{idx}. **{alt.get('title', '')}** — {alt.get('rationale', '')} "
                        f"(refs: {', '.join(str(r) for r in (alt.get('reference_ids') or []))})"
                    )
            lines.append("")
        sel = item["draft"].get("selected")
        if isinstance(sel, dict):
            lines.append(f"## Propuesta seleccionada: {sel.get('title', '')}")
            lines.append(f"- **Pregunta:** {sel.get('question', '')}")
            lines.append(f"- **Objetivo:** {sel.get('objective', '')}")
            lines.append(f"- **Metodología:** {sel.get('methodology', '')}")
            lines.append(f"- **Datos:** {sel.get('data_requirements', '')}")
            lines.append(f"- **Métricas:** {sel.get('evaluation_metrics', '')}")
            lines.append(f"- **Plan:** {sel.get('plan', '')}")
            lines.append(f"- **Referencias:** {sel.get('reference_ids', [])}")
            lines.append(f"- **Limitaciones:** {sel.get('limitations', '')}")
            lines.append(f"- **Supuestos:** {sel.get('assumptions', '')}")
    if item.get("limitations"):
        lines.append("")
        lines.append("## Limitaciones declaradas")
        for lim in item["limitations"]:
            lines.append(f"- {lim}")
    return "\n".join(lines).strip() + "\n"


def create_blind_review_pack(
    entries: list[dict[str, Any]],
    *,
    seed: int = 20261201,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Generate a strictly whitelisted, sanitized blind review pack and sealed key map.

    Each entry in `entries` must contain:
    `{case_id, system, repeat_id, category, query, run_result}`.
    Excludes `system`, `run_id`, `metrics`, `trace_path`, `validation`, agent names,
    and raw Report Generator headers.
    """
    shuffled = list(entries)
    rng = random.Random(seed)
    rng.shuffle(shuffled)

    blind_items: list[dict[str, Any]] = []
    key_map: dict[str, dict[str, Any]] = {}

    for idx, entry in enumerate(shuffled, 1):
        system = str(entry["system"])
        if system not in VALID_SYSTEMS:
            raise ValueError(f"Invalid system in blind pack entry: {system!r}")
        category = str(entry["category"])
        if category not in VALID_CATEGORY_SET:
            raise ValueError(f"Invalid category in blind pack entry: {category!r}")
        repeat_id = int(entry.get("repeat_id", 1))
        run_res = entry["run_result"] if isinstance(entry.get("run_result"), dict) else {}
        task = run_res.get("task") if isinstance(run_res.get("task"), dict) else {}
        draft = run_res.get("draft") if isinstance(run_res.get("draft"), dict) else {}
        selected = draft.get("selected") if isinstance(draft.get("selected"), dict) else None

        blind_id = f"BLIND_{idx:03d}"
        whitelisted_draft = {
            "alternatives": [
                {
                    "title": alt.get("title"),
                    "rationale": alt.get("rationale"),
                    "reference_ids": list(alt.get("reference_ids") or []),
                }
                for alt in (draft.get("alternatives") or [])
                if isinstance(alt, dict)
            ],
            "selected": (
                {
                    "title": selected.get("title"),
                    "question": selected.get("question"),
                    "objective": selected.get("objective"),
                    "methodology": selected.get("methodology"),
                    "data_requirements": selected.get("data_requirements"),
                    "evaluation_metrics": selected.get("evaluation_metrics"),
                    "plan": selected.get("plan"),
                    "reference_ids": list(selected.get("reference_ids") or []),
                    "limitations": selected.get("limitations"),
                    "assumptions": selected.get("assumptions"),
                }
                if selected is not None
                else None
            ),
        }

        item: dict[str, Any] = {
            "blind_id": blind_id,
            "case_id": str(entry["case_id"]),
            "repeat_id": repeat_id,
            "category": category,
            "query": _sanitize_blind_text(entry.get("query") or task.get("retrieval_query") or ""),
            "status": str(run_res.get("status") or "FAILED"),
            "task": {
                "unknowns": _sanitize_blind_structure(list(task.get("unknowns") or [])),
                "clarification_questions": _sanitize_blind_structure(
                    list(task.get("clarification_questions") or [])
                ),
            },
            "draft": _sanitize_blind_structure(whitelisted_draft),
            "limitations": _sanitize_blind_structure(list(run_res.get("limitations") or [])),
        }
        item["rendered_markdown"] = _render_neutral_blind_markdown(item)
        blind_items.append(item)

        key_map[blind_id] = {
            "case_id": str(entry["case_id"]),
            "system": system,
            "repeat_id": repeat_id,
            "category": category,
            "run_id": run_res.get("run_id"),
        }

    return blind_items, key_map


def unblind_rubric_ratings(
    ratings: list[dict[str, Any]],
    key_map: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    """Convert independent blind rubric ratings into atomic `scores.csv` rows."""
    rows: list[dict[str, str]] = []
    for rating in ratings:
        blind_id = str(rating["blind_id"])
        if blind_id not in key_map:
            raise ValueError(f"Unknown blind_id: {blind_id!r}")
        meta = key_map[blind_id]
        evaluator = str(rating["evaluator"])
        notes = str(rating.get("notes") or "rubric evaluation").strip()

        vals: list[int] = []
        missing_criteria: list[str] = []
        for criterion in RUBRIC_CRITERIA:
            raw = rating.get(criterion)
            if raw is None or raw == "":
                missing_criteria.append(criterion)
                rows.append(
                    format_score_row(
                        case_id=meta["case_id"],
                        system=meta["system"],
                        repeat_id=int(meta["repeat_id"]),
                        category=meta["category"],
                        evaluator=evaluator,
                        metric=f"coherence_{criterion}",
                        value=None,
                        reason=notes if notes.startswith("N/A:") else f"N/A: {notes}",
                    )
                )
            else:
                score = int(raw)
                if score not in {0, 1, 2}:
                    raise ValueError(f"Rubric score for {criterion} must be 0, 1, or 2; got {score}")
                vals.append(score)
                rows.append(
                    format_score_row(
                        case_id=meta["case_id"],
                        system=meta["system"],
                        repeat_id=int(meta["repeat_id"]),
                        category=meta["category"],
                        evaluator=evaluator,
                        metric=f"coherence_{criterion}",
                        value=score,
                        reason=notes,
                    )
                )

        total_criteria = len(RUBRIC_CRITERIA)
        if missing_criteria or len(vals) != total_criteria:
            base_note = notes[4:].strip() if notes.startswith("N/A:") else notes
            if not vals:
                total_reason = f"N/A: 0/{total_criteria} criteria rated ({base_note})"
            else:
                total_reason = (
                    f"N/A: incomplete rubric ({len(vals)}/{total_criteria} criteria rated; "
                    f"missing={','.join(missing_criteria)}; {base_note})"
                )
            rows.append(
                format_score_row(
                    case_id=meta["case_id"],
                    system=meta["system"],
                    repeat_id=int(meta["repeat_id"]),
                    category=meta["category"],
                    evaluator=evaluator,
                    metric="coherence_total",
                    value=None,
                    reason=total_reason,
                )
            )
        else:
            rows.append(
                format_score_row(
                    case_id=meta["case_id"],
                    system=meta["system"],
                    repeat_id=int(meta["repeat_id"]),
                    category=meta["category"],
                    evaluator=evaluator,
                    metric="coherence_total",
                    value=sum(vals),
                    reason=f"{notes} ({len(vals)}/{total_criteria} criteria rated)",
                )
            )
    return rows


def compute_inter_rater_agreement(
    ratings_a: list[dict[str, Any]],
    ratings_b: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Compute exact agreement %, MAE, and explicit denominator per rubric criterion."""
    by_id_a = {str(r["blind_id"]): r for r in ratings_a}
    by_id_b = {str(r["blind_id"]): r for r in ratings_b}
    all_ids = sorted(set(by_id_a) | set(by_id_b))
    common_ids = sorted(set(by_id_a) & set(by_id_b))
    n_total = len(all_ids)
    n_common = len(common_ids)
    n_unmatched = n_total - n_common

    summary: dict[str, dict[str, Any]] = {}
    for criterion in RUBRIC_CRITERIA:
        diffs: list[int] = []
        exact = 0
        for bid in common_ids:
            va = by_id_a[bid].get(criterion)
            vb = by_id_b[bid].get(criterion)
            if va is None or va == "" or vb is None or vb == "":
                continue
            ia, ib = int(va), int(vb)
            diffs.append(abs(ia - ib))
            if ia == ib:
                exact += 1
        n = len(diffs)
        summary[criterion] = {
            "n_compared": n,
            "n_common_items": n_common,
            "n_total_items": n_total,
            "n_missing": n_total - n,
            "n_unmatched_ids": n_unmatched,
            "denominator": f"{n}/{n_total}",
            "exact_agreement_pct": round(100.0 * exact / n, 2) if n else None,
            "mae": round(sum(diffs) / float(n), 4) if n else None,
        }
    return summary


# ---------------------------------------------------------------------------
# A/B paired evaluation & category-sliced aggregation
# ---------------------------------------------------------------------------


def run_ab_evaluation(
    cases: list[dict[str, str]],
    *,
    baseline_runner: Callable[..., dict[str, Any]] = run_baseline,
    multiagent_runner: Callable[..., dict[str, Any]] | None = None,
    repeat_case_ids: tuple[str, ...] | list[str] = (),
    repetitions: int = 3,
    config: dict[str, Any] | None = None,
    blind_seed: int = 20261201,
    relevance_by_case: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    """Run paired A/B evaluation with identical effective queries and post-hoc validator.

    Separates primary executions (`repeat_id=1`) from repeated executions (`repeat_id=2..repetitions`).
    """
    cfg = load_project_config(config)
    rules = cfg.get("rules") if cfg.get("rules") is not None else load_rules(
        cfg.get("rules_path", "data/grounding_rules.json")
    )
    validator = cfg.get("validator")
    data_engine = cfg.get("data_engine")
    corpus_index: dict[str, dict[str, str]] | None = None
    if data_engine is None:
        corpus_path = _resolve_repo_path(cfg.get("corpus_path", "data/documents.csv"))
        if corpus_path.is_file():
            corpus_index, _ = load_corpus_index(corpus_path)

    repeat_set = set(repeat_case_ids)
    all_score_rows: list[dict[str, str]] = []
    blind_entries: list[dict[str, Any]] = []
    pair_records: list[dict[str, Any]] = []

    shared_limiter = cfg.get("rate_limiter")
    if shared_limiter is not None and not isinstance(shared_limiter, SharedRateLimiter):
        raise TypeError("config['rate_limiter'] must be a SharedRateLimiter instance or None")
    if shared_limiter is None:
        shared_limiter = SharedRateLimiter(
            max_rpm=int(cfg.get("max_requests_per_minute", 12)),
            min_spacing_s=float(cfg.get("min_request_spacing_seconds", 5.0)),
            clock=cfg.get("clock") or time.monotonic,
            sleep_fn=cfg.get("sleep_fn") or time.sleep,
        )

    for case in cases:
        case_id = case["case_id"]
        category = case["category"]
        n_repeats = repetitions if case_id in repeat_set else 1
        if n_repeats not in VALID_REPEAT_IDS:
            raise ValueError(f"repetitions must be in {sorted(VALID_REPEAT_IDS)}, got {n_repeats}")

        for repeat_id in range(1, n_repeats + 1):
            req = case_to_request(case)
            effective_query = build_effective_query(req)
            req["retrieval_query"] = effective_query

            systems_to_run: list[tuple[str, Callable[..., dict[str, Any]]]] = [("A", baseline_runner)]
            if multiagent_runner is not None:
                systems_to_run.append(("B", multiagent_runner))

            pair_out: dict[str, Any] = {
                "case_id": case_id,
                "category": category,
                "repeat_id": repeat_id,
                "effective_query": effective_query,
                "arms": {},
            }

            for sys_label, runner in systems_to_run:
                arm_cfg = dict(cfg)
                arm_cfg["run_id"] = f"{case_id}_{sys_label}_r{repeat_id}"
                arm_cfg["rate_limiter"] = shared_limiter
                arm_cfg.setdefault("clock", shared_limiter.clock)
                arm_cfg.setdefault("sleep_fn", shared_limiter.sleep_fn)
                before_calls = shared_limiter.call_count
                if runner is not run_baseline and shared_limiter.call_count > 0:
                    shared_limiter.wait_for_slot()
                run_res = runner(dict(req), config=arm_cfg)
                reported_calls = (run_res.get("metrics") or {}).get("llm_calls")
                if (
                    shared_limiter.call_count == before_calls
                    and type(reported_calls) is int
                    and reported_calls > 0
                ):
                    shared_limiter.record_call()
                rows, ph_val = extract_auto_score_rows(
                    run_res,
                    case_id=case_id,
                    system=sys_label,
                    repeat_id=repeat_id,
                    category=category,
                    rules=rules,
                    validator=validator,
                    data_engine=data_engine,
                    corpus_index=corpus_index,
                    relevance_labels=(relevance_by_case or {}).get(case_id),
                )
                all_score_rows.extend(rows)
                pair_out["arms"][sys_label] = {
                    "run_id": run_res.get("run_id"),
                    "status": run_res.get("status"),
                    "post_hoc_validation": ph_val,
                    "metrics": run_res.get("metrics"),
                }
                blind_entries.append(
                    {
                        "case_id": case_id,
                        "system": sys_label,
                        "repeat_id": repeat_id,
                        "category": category,
                        "query": effective_query,
                        "run_result": run_res,
                    }
                )

            pair_records.append(pair_out)

    blind_items, blind_key_map = create_blind_review_pack(blind_entries, seed=blind_seed)
    return {
        "pairs": pair_records,
        "score_rows": all_score_rows,
        "blind_items": blind_items,
        "blind_key_map": blind_key_map,
        "summary_primary": summarize_scores_by_category(all_score_rows, primary_only=True),
        "summary_repetitions": summarize_repetitions(all_score_rows),
    }


def summarize_scores_by_category(
    score_rows: list[dict[str, Any]],
    *,
    primary_only: bool = True,
) -> dict[str, Any]:
    """Aggregate atomic scores broken down by (system, category, metric) with explicit n & N/A counts."""
    grouped: dict[tuple[str, str, str], list[float | None]] = {}
    for row in score_rows:
        if primary_only and int(row["repeat_id"]) != 1:
            continue
        key = (str(row["system"]), str(row["category"]), str(row["metric"]))
        raw_val = row.get("value")
        val = None if (raw_val is None or raw_val == "") else float(raw_val)
        grouped.setdefault(key, []).append(val)

    out: dict[str, Any] = {}
    for (system, category, metric), values in sorted(grouped.items()):
        valid = [v for v in values if v is not None]
        out.setdefault(system, {}).setdefault(category, {})[metric] = {
            "n_total": len(values),
            "n_valid": len(valid),
            "n_na": len(values) - len(valid),
            "mean": round(statistics.fmean(valid), 6) if valid else None,
            "median": round(statistics.median(valid), 6) if valid else None,
            "min": round(min(valid), 6) if valid else None,
            "max": round(max(valid), 6) if valid else None,
        }
    return _ensure_no_nan(out)


def summarize_repetitions(score_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute dispersion only over cases that actually have multiple repeats (repeat_id > 1)."""
    by_case_sys: dict[tuple[str, str], set[int]] = {}
    for row in score_rows:
        by_case_sys.setdefault((str(row["case_id"]), str(row["system"])), set()).add(int(row["repeat_id"]))
    repeated_keys = {k for k, reps in by_case_sys.items() if len(reps) > 1}

    grouped: dict[tuple[str, str, str], list[float]] = {}
    for row in score_rows:
        ck = (str(row["case_id"]), str(row["system"]))
        if ck not in repeated_keys:
            continue
        raw_val = row.get("value")
        if raw_val is None or raw_val == "":
            continue
        grouped.setdefault((ck[0], ck[1], str(row["metric"])), []).append(float(raw_val))

    out: dict[str, Any] = {}
    for (case_id, system, metric), vals in sorted(grouped.items()):
        out.setdefault(case_id, {}).setdefault(system, {})[metric] = {
            "n": len(vals),
            "mean": round(statistics.fmean(vals), 6),
            "stdev": round(statistics.stdev(vals), 6) if len(vals) >= 2 else 0.0,
            "min": round(min(vals), 6),
            "max": round(max(vals), 6),
        }
    return _ensure_no_nan(out)
