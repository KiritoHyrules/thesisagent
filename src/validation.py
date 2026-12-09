"""I3 — V01: validación determinista y conocimiento de grounding.

Implementa los contratos ratificados en A03 y docs/PLAN_OPERATIVO.md (§5, §7, §8):
- validate_proposal(draft, task, evidence, rules) -> dict
- grounding_hints(task, findings, rules) -> list[dict]
- merge_llm_review(deterministic_result, llm_review) -> dict
- load_grounding_rules(path) -> list[dict]
- compute_completeness(draft, validation_result) -> dict
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from src.constraints import extract_declared
from src.identifiers import is_research_line_id

RULE_KEYS = ("rule_id", "condition", "guidance", "source_url", "source_note", "kind")
VALID_RULE_KINDS = frozenset({"design_policy", "methodological", "institutional"})
VALID_SEVERITIES = frozenset({"CRITICAL", "WARNING", "INFO"})
VALID_STATUSES = frozenset({"PASS", "REVISE", "INSUFFICIENT"})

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

CODE_TO_RULE_IDS: dict[str, tuple[str, ...]] = {
    "REF_UNKNOWN": ("GR001",),
    "CLAIM_UNSUPPORTED": ("GR001",),
    "DATA_ACCESS_UNKNOWN": ("GR002",),
    "METHOD_MISMATCH": ("GR003",),
    "CONSTRAINT_VIOLATION": ("GR003",),
    "METRIC_MISMATCH": ("GR004",),
    "PLAN_OUT_OF_RANGE": ("GR005",),
    "EMPTY_EVIDENCE": ("GR006",),
    "MISSING_ADVISOR_DISCLAIMER": ("GR007",),
    "MISSING_REQUIRED_FIELD": ("GR008",),
    "ROLE_FORMAT": ("GR010",),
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
    r"\bconfidencial(?:es)?\b",
    r"\bsin\s+permiso\b",
    r"\bno\s+(?:tengo|cuento\s+con|poseo|existe)\s+permiso\b",
    r"\bsin\s+autorizaci[oó]n\b",
    r"\bno\s+verificad[oa]\b",
    r"\bhistorias?\s+cl[ií]nicas?\b",
    r"\belectronic\s+health\s+records?\b",
    r"\behr\b",
    r"\bregistros?\s+cl[ií]nicos?\b",
    r"\bhistoriales?\s+privados?\b",
    r"\bclientes?\s+de\s+un\s+banco\b",
    r"\bprivate_unverified\b",
    r"\bunverified\s+access\b",
    r"\bno\s+aprobaci[oó]n\s+[eé]tica\b",
    r"\bsin\s+aprobaci[oó]n\s+[eé]tica\b",
)

_EXPLICIT_UNAUTHORIZED_USE_PATTERNS = (
    r"\bsin\s+permiso\b",
    r"\bsin\s+autorizaci[oó]n\b",
    r"\bsin\s+aprobaci[oó]n\s+[eé]tica\b",
    r"\bno\s+(?:tengo|cuento\s+con|poseo|existe|se\s+cuenta\s+con|dispone\s+de)\s+(?:permiso|autorizaci[oó]n|aprobaci[oó]n)\b",
)

_PUBLIC_ALTERNATIVE_PATTERNS = (
    r"\bdatos?\s+p[uú]blicos?\b",
    r"\bdatasets?\s+p[uú]blicos?\b",
    r"\bconjuntos?\s+de\s+datos?\s+p[uú]blicos?\b",
    r"\b(?:datos?|datasets?|conjuntos?\s+de\s+datos?|repositorios?|fuentes?)\s+abiert[oa]s?\b",
    r"\bopen[\s-]?source\b",
    r"\bopen\s+data\b",
    r"\bpublic\s+dataset\b",
    r"\banonimizad[oa]s?\b",
    r"\bsint[eé]tic[oa]s?\b",
    r"\bbenchmark\b",
    r"\brepositorios?\s+p[uú]blicos?\b",
    r"\bgithub\b",
    r"\bkaggle\b",
    r"\buci\b",
)

_AUTHORIZATION_CONDITION_PATTERNS = (
    r"\bcondici[oó]n\s+de\s+acceso\b",
    r"\bcondicionad[oa]\s+a\s+(?:permiso|autorizaci[oó]n|aprobaci[oó]n|convenio)\b",
    r"\bsujet[oa]\s+a\s+(?:permiso|autorizaci[oó]n|aprobaci[oó]n|convenio)\b",
    r"\brequiere\s+(?:permiso|autorizaci[oó]n|aprobaci[oó]n|convenio)\b",
    r"\bprevia\s+(?:autorizaci[oó]n|aprobaci[oó]n)\b",
    r"\bno\s+se\s+asume\s+(?:acceso|disponibilidad)\b",
    r"\baprobaci[oó]n\s+[eé]tica\b",
    r"\bcomit[eé]\s+de\s+[eé]tica\b",
)

_PUBLIC_OR_CONDITIONAL_DATA_PATTERNS = (
    *_PUBLIC_ALTERNATIVE_PATTERNS,
    *_AUTHORIZATION_CONDITION_PATTERNS,
)

_ASSUMED_CONFIRMED_ACCESS_PATTERNS = (
    r"\bacceso\s+confirmado\b",
    r"\bse\s+cuenta\s+con\s+(?:acceso|permiso|los\s+datos\s+privados)\b",
    r"\bdisponibilidad\s+confirmada\b",
    r"\bcon\s+acceso\s+garantizado\b",
    r"\bdatos\s+privados\s+disponibles\b",
)

_DATA_ACCESS_DECLARATION_PATTERNS = (
    *_PUBLIC_OR_CONDITIONAL_DATA_PATTERNS,
    r"\blicencia\b",
    r"\bacceso\b",
    r"\bdisponibilidad\b",
    r"\bpermiso\b",
    r"\bautorizaci[oó]n\b",
    r"\bp[uú]blic[oa]s?\b",
    r"\bprivad[oa]s?\b",
)

_NO_GPU_PATTERNS = (
    r"\bsin\s+gpu\b",
    r"\bno\s+gpu\b",
    r"\bcpu[\s-]?only\b",
    r"\bsolo\s+cpu\b",
    r"\bsin\s+tarjeta\s+gr[aá]fica\b",
    r"\blaptop\s+(?:b[aá]sica|est[aá]ndar|sin\s+gpu)\b",
    r"\bhardware\s+limitado\b",
)

_HEAVY_COMPUTE_PATTERNS = (
    r"\bred(?:es)?\s+neuronal(?:es)?\s+profund[oa]s?\b",
    r"\bdeep\s+learning\s+desde\s+cero\b",
    r"\bpreentrenar\b",
    r"\bpre[\s-]?training\b",
    r"\bentrenar\s+(?:un\s+|una\s+)?(?:llm|modelo\s+de\s+lenguaje|transformer|red\s+profunda|cnn|gan)\b",
    r"\bentrenamiento\s+desde\s+cero\b",
    r"\b70\s*(?:b|mil\s+millones)\b",
    r"\bmulti[\s-]?gpu\b",
    r"\bcl[uú]ster\s+de\s+gpu\b",
    r"\bgpu\s+dedicada\b",
    r"\ba100\b",
    r"\bv100\b",
)

_ZERO_BUDGET_PATTERNS = (
    r"\bs/\s*0(?:\.0+)?\b",
    r"\b\$\s*0(?:\.0+)?\b",
    r"\bpresupuesto\s*(?:de\s*)?(?:s/\s*)?0\b",
    r"\bsin\s+presupuesto\b",
    r"\bcosto\s+cero\b",
    r"\bsin\s+costo\b",
    r"\bgratuit[oa]\b",
    r"\bfree\s+tier\b",
)

_PAID_RESOURCE_PATTERNS = (
    r"\blicencia\s+comercial\b",
    r"\blicencias?\s+de\s+pago\b",
    r"\bsuscripci[oó]n\s+pagada\b",
    r"\bcomprar\s+(?:dataset|datos|licencia|servidor)\b",
    r"\bdataset\s+de\s+pago\b",
    r"\balquiler\s+de\s+(?:gpu|servidores)\b",
    r"\binstancias?\s+pagadas?\b",
    r"\bapi\s+de\s+pago\b",
    r"\bpaid\s+api\b",
    r"\bcloud\s+de\s+pago\b",
    r"\bservicio\s+comercial\s+pagado\b",
)

_NON_ML_CONSTRAINT_PATTERNS = (
    r"\bsin\s+(?:usar\s+)?machine\s+learning\b",
    r"\bsin\s+(?:usar\s+)?aprendizaje\s+autom[aá]tico\b",
    r"\bno[\s-]?ml\b",
    r"\bwithout\s+machine\s+learning\b",
    r"\bno\s+usar\s+ml\b",
)

_ML_METHOD_PATTERNS = (
    r"\bmachine\s+learning\b",
    r"\baprendizaje\s+autom[aá]tico\b",
    r"\baprendizaje\s+profundo\b",
    r"\bdeep\s+learning\b",
    r"\bred(?:es)?\s+neuronal(?:es)?\b",
    r"\bxgboost\b",
    r"\brandom\s+forest\b",
    r"\bsvm\b",
    r"\bsupport\s+vector\s+machine\b",
    r"\bgradient\s+boosting\b",
)

_CLASSIFICATION_METRIC_PATTERNS = (
    r"\baccuracy\b",
    r"\bexactitud\b",
    r"\bf1(?:[\s-]?score)?\b",
    r"\bprecision\b",
    r"\bprecisi[oó]n\b",
    r"\brecall\b",
    r"\bsensibilidad\b",
    r"\broc[\s-]?auc\b",
    r"\bauc\b",
    r"\bmatriz\s+de\s+confusi[oó]n\b",
)

_NON_CLASSIFICATION_METRIC_PATTERNS = (
    r"\bmae\b",
    r"\brmse\b",
    r"\bmse\b",
    r"\br2\b",
    r"\bmape\b",
    r"\biso(?:/iec)?\s*250\d\d\b",
    r"\bmantenibilidad\b",
    r"\bcomplejidad\s+ciclom[aá]tica\b",
    r"\bacoplamiento\b",
    r"\bcohesi[oó]n\b",
    r"\blatencia\b",
    r"\bthroughput\b",
    r"\btiempo\s+de\s+respuesta\b",
    r"\bcobertura\s+de\s+pruebas\b",
    r"\btest\s+coverage\b",
    r"\busabilidad\b",
    r"\bsatisfacci[oó]n\b",
    r"\bsaturaci[oó]n\s+te[oó]rica\b",
    r"\btriangulaci[oó]n\b",
    r"\bkappa\b",
)

_NON_CLASSIFICATION_METHOD_PATTERNS = (
    r"\barquitectura\s+(?:hexagonal|de\s+software|de\s+microservicios)\b",
    r"\bcalidad\s+de\s+software\b",
    r"\biso(?:/iec)?\s*250\d\d\b",
    r"\bmantenibilidad\b",
    r"\bestudio\s+cualitativo\b",
    r"\bgrounded\s+theory\b",
    r"\bteor[ií]a\s+fundamentada\b",
    r"\brevisi[oó]n\s+sistem[aá]tica\b",
    r"\bregresi[oó]n\s+lineal\b",
    r"\bpron[oó]stico\s+de\s+series?\s+temporales?\b",
)

_ADVISOR_DISCLAIMER_PATTERNS = (
    r"\basesor\b",
    r"\btutor\b",
    r"\badvisor\b",
    r"\bsupervisor\b",
    r"\basistencia\s+preliminar\b",
    r"\bapoyo\s+preliminar\b",
    r"\brevisi[oó]n\s+humana\b",
    r"\baprobaci[oó]n\s+institucional\b",
)

_NEGATION_PREFIX = (
    r"(?:sin|no\s+(?:se\s+)?(?:us\w*|utiliz\w*|emple\w*|entren\w*|requier\w*|necesit\w*|"
    r"aplic\w*|preentren\w*|incluy\w*|inclu\w*|fuerz\w*|forz\w*|asum\w*|dispon\w*|"
    r"cont\w*|cuent\w*|habr\w*|hay|exist\w*|trabaj\w*|depende\w*|recurr\w*)|"
    r"evita\w*|descarta\w*|excluy\w*|exclu\w*|prescind\w*|reemplaz\w*|sustituy\w*|"
    r"en\s+lugar\s+de|en\s+vez\s+de|a\s+diferencia\s+de|instead\s+of|without|"
    r"not\s+(?:us\w*|rely\w*|requir\w*|assum\w*))"
)


def _normalize_text(text: str) -> str:
    lowered = text.strip().lower()
    decomposed = unicodedata.normalize("NFKD", lowered)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.split())


def _is_substantive_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    norm = _normalize_text(value)
    if not norm or norm in _PLACEHOLDER_TOKENS:
        return False
    return any(ch.isalnum() for ch in norm)


def _flatten_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, list):
        parts = [_flatten_text(item) for item in value]
        return " ".join(part for part in parts if part)
    if isinstance(value, dict):
        parts = [_flatten_text(v) for v in value.values()]
        return " ".join(part for part in parts if part)
    return ""


def _is_substantive_field(value: Any) -> bool:
    if isinstance(value, str):
        return _is_substantive_text(value)
    if isinstance(value, list):
        return any(_is_substantive_field(item) for item in value)
    if isinstance(value, dict):
        return any(_is_substantive_field(v) for v in value.values())
    return False


def is_valid_http_url(url: Any) -> bool:
    """Validate http/https URL syntax locally without live HTTP requests."""
    if not isinstance(url, str):
        return False
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False
    parsed = urlsplit(cleaned)
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)


def _matches_any(text: str, patterns: tuple[str, ...]) -> bool:
    if not text:
        return False
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def _matches_positive(text: str, patterns: tuple[str, ...]) -> bool:
    """Return True if any pattern appears outside an explicit negation clause."""
    if not text:
        return False
    clauses = re.split(r"[.;\n]+", text)
    for clause in clauses:
        cleaned = clause.strip()
        if not cleaned:
            continue
        for pattern in patterns:
            for match in re.finditer(pattern, cleaned, flags=re.IGNORECASE):
                prefix = cleaned[max(0, match.start() - 80) : match.start()]
                if re.search(_NEGATION_PREFIX + r"\s*$", prefix, flags=re.IGNORECASE):
                    continue
                if re.search(
                    _NEGATION_PREFIX + r"\b[^,;]{0,65}$", prefix, flags=re.IGNORECASE
                ):
                    continue
                return True
    return False


def load_grounding_rules(path: str | Path) -> list[dict]:
    """Load and validate grounding_rules.json against the §5.1/A03 schema."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("RULES_SCHEMA: grounding rules must be a JSON list")
    validated: list[dict] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"RULES_SCHEMA: rule at index {idx} must be an object")
        missing = [k for k in RULE_KEYS if k not in item]
        if missing:
            raise ValueError(f"RULES_SCHEMA: rule {idx} missing keys {missing}")
        rule_id = item["rule_id"]
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise ValueError(f"RULES_SCHEMA: invalid rule_id at index {idx}")
        if rule_id in seen_ids:
            raise ValueError(f"RULES_DUPLICATE_ID: {rule_id}")
        seen_ids.add(rule_id)
        kind = item["kind"]
        if kind not in VALID_RULE_KINDS:
            raise ValueError(f"RULES_KIND: invalid kind '{kind}' in {rule_id}")
        source_url = item["source_url"]
        if kind == "design_policy":
            if source_url is not None:
                raise ValueError(
                    f"RULES_SOURCE_URL: design_policy rule {rule_id} must have source_url=null"
                )
        else:
            if not is_valid_http_url(source_url):
                raise ValueError(
                    f"RULES_SOURCE_URL: {kind} rule {rule_id} requires a valid http/https source_url"
                )
        for text_key in ("condition", "guidance", "source_note"):
            if not _is_substantive_text(item[text_key]):
                raise ValueError(f"RULES_REQUIRED: {rule_id}.{text_key} must be non-empty")
        validated.append({k: item[k] for k in RULE_KEYS})
    return validated


def _available_rule_ids(rules: list[dict] | None) -> set[str]:
    if not isinstance(rules, list):
        return set()
    return {
        r["rule_id"]
        for r in rules
        if isinstance(r, dict) and isinstance(r.get("rule_id"), str) and r["rule_id"].strip()
    }


def _resolve_rule_ids(code: str, available_ids: set[str]) -> list[str]:
    canonical = CODE_TO_RULE_IDS.get(code, ())
    if not available_ids:
        return []
    return [rid for rid in canonical if rid in available_ids]


def _make_finding(
    *,
    code: str,
    severity: str,
    field: str,
    message: str,
    action: str,
    available_rule_ids: set[str],
    reference_ids: list[str] | None = None,
    rule_ids: list[str] | None = None,
) -> dict:
    resolved_rules = (
        [rid for rid in rule_ids if not available_rule_ids or rid in available_rule_ids]
        if rule_ids is not None
        else _resolve_rule_ids(code, available_rule_ids)
    )
    return {
        "code": code,
        "severity": severity,
        "field": field,
        "message": message,
        "reference_ids": list(reference_ids or []),
        "rule_ids": resolved_rules,
        "action": action,
        "source": "deterministic",
    }


def _parse_positive_months(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if isinstance(value, str):
        match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mes(?:es)?|months?)\b", value, re.IGNORECASE)
        if match:
            parsed = float(match.group(1))
            return parsed if parsed > 0 else None
        stripped = value.strip()
        if re.fullmatch(r"\d+(?:\.\d+)?", stripped):
            parsed = float(stripped)
            return parsed if parsed > 0 else None
    return None


def _extract_task_constraints(task: dict | None) -> dict[str, Any]:
    """Extract declared constraints from TaskSpec without inventing undeclared values."""
    if not isinstance(task, dict):
        return {
            "months": None,
            "budget_zero": False,
            "budget_declared": False,
            "no_gpu": False,
            "hardware_declared": False,
            "private_data_unverified": False,
            "data_access_declared": False,
            "non_ml_requested": False,
            "institutional_context": False,
            "raw_text": "",
        }

    constraints = task.get("constraints")
    constraints_dict = constraints if isinstance(constraints, dict) else {}
    constraints_list = constraints if isinstance(constraints, list) else []

    months = _parse_positive_months(constraints_dict.get("months"))
    if months is None:
        months = _parse_positive_months(task.get("months"))
    if months is None and constraints_list:
        for item in constraints_list:
            months = _parse_positive_months(item)
            if months is not None:
                break

    budget_val = constraints_dict.get("budget", task.get("budget"))
    hardware_val = constraints_dict.get("hardware", task.get("hardware"))
    data_access_val = constraints_dict.get("data_access", task.get("data_access"))
    data_constraints_val = constraints_dict.get(
        "data_constraints", task.get("data_constraints")
    )
    no_ml_flag = constraints_dict.get("no_ml", task.get("no_ml"))

    # Fallback to explicit language only when the structured field is missing.
    declared = extract_declared(_flatten_text(task.get("scope")))
    if months is None:
        months = declared["months"]
    if budget_val is None:
        budget_val = declared["budget"]
    if hardware_val is None:
        hardware_val = declared["hardware"]
    if data_access_val is None:
        data_access_val = declared["data_access"]
    if not data_constraints_val:
        data_constraints_val = declared["data_constraints"]

    constraint_text = " ".join(
        part
        for part in (
            _flatten_text(constraints),
            _flatten_text(budget_val),
            _flatten_text(hardware_val),
            _flatten_text(data_access_val),
            _flatten_text(data_constraints_val),
            _flatten_text(task.get("query")),
            _flatten_text(task.get("retrieval_query")),
            _flatten_text(task.get("scope")),
            _flatten_text(task.get("research_interest")),
        )
        if part
    )

    budget_zero = False
    if isinstance(budget_val, (int, float)) and not isinstance(budget_val, bool):
        budget_zero = budget_val == 0
    elif _matches_any(_flatten_text(budget_val), _ZERO_BUDGET_PATTERNS):
        budget_zero = True
    elif _matches_any(constraint_text, _ZERO_BUDGET_PATTERNS):
        budget_zero = True

    budget_declared = (budget_val is not None) or budget_zero
    no_gpu = _matches_any(_flatten_text(hardware_val), _NO_GPU_PATTERNS) or _matches_any(
        constraint_text, _NO_GPU_PATTERNS
    )
    hardware_declared = (hardware_val is not None) or no_gpu

    private_data_unverified = _matches_any(
        _flatten_text(data_access_val), _PRIVATE_DATA_PATTERNS
    ) or _matches_any(
        _flatten_text(data_constraints_val), _PRIVATE_DATA_PATTERNS
    ) or _matches_any(constraint_text, _PRIVATE_DATA_PATTERNS)

    data_access_declared = (
        data_access_val is not None
        or bool(data_constraints_val)
        or private_data_unverified
    )

    non_ml_requested = bool(no_ml_flag is True) or _matches_any(
        constraint_text, _NON_ML_CONSTRAINT_PATTERNS
    )

    inst_text = " ".join(
        part
        for part in (
            _flatten_text(task.get("career")),
            _flatten_text(task.get("scope")),
            _flatten_text(task.get("institution")),
            _flatten_text(constraints_dict.get("career")),
        )
        if part
    )
    institutional_context = bool(
        re.search(
            r"\b(?:ingenier[ií]a\s+de\s+sistemas|fiis|uni|universidad\s+nacional\s+de\s+ingenier[ií]a)\b",
            inst_text,
            flags=re.IGNORECASE,
        )
    )

    return {
        "months": months,
        "budget_zero": budget_zero,
        "budget_declared": budget_declared,
        "no_gpu": no_gpu,
        "hardware_declared": hardware_declared,
        "private_data_unverified": private_data_unverified,
        "data_access_declared": data_access_declared,
        "non_ml_requested": non_ml_requested,
        "institutional_context": institutional_context,
        "raw_text": constraint_text,
    }


def _index_evidence_documents(evidence: dict | None) -> tuple[dict[str, dict], bool]:
    if not isinstance(evidence, dict):
        return {}, False
    docs = evidence.get("documents")
    if not isinstance(docs, list) or len(docs) == 0:
        return {}, False
    by_id: dict[str, dict] = {}
    for doc in docs:
        if isinstance(doc, dict) and isinstance(doc.get("document_id"), str):
            doc_id = doc["document_id"].strip()
            if doc_id:
                by_id[doc_id] = doc
    if not by_id:
        return {}, False
    if evidence.get("coverage_sufficient") is False:
        return by_id, False
    return by_id, True


def _evidence_content(evidence: dict | None) -> tuple[int, int, bool]:
    """Return (documents, documents with content, explicit_contract).

    Only the new EvidencePack declares ``statistics.content``; synthetic legacy
    fixtures without it are not reclassified.
    """
    if not isinstance(evidence, dict):
        return 0, 0, False
    stats = evidence.get("statistics") or {}
    declared = stats.get("content") if isinstance(stats, dict) else None
    if isinstance(declared, dict) and isinstance(declared.get("documents"), int):
        total = declared["documents"]
        with_content = declared.get("with_abstract")
        if not isinstance(with_content, int):
            with_content = 0
        return total, with_content, True
    docs = [doc for doc in (evidence.get("documents") or []) if isinstance(doc, dict)]
    total = len(docs)
    with_content = 0
    for doc in docs:
        abstract = doc.get("abstract")
        if (isinstance(abstract, str) and abstract.strip()) or doc.get("abstract_available") is True:
            with_content += 1
    return total, with_content, False


def _validate_reference_ids(
    ref_ids: Any,
    docs_by_id: dict[str, dict],
) -> tuple[list[str], list[str], list[str], bool]:
    """Return (unknown_document_ids, valid_document_ids, line_ids, structure_ok)."""
    if not isinstance(ref_ids, list):
        return [], [], [], False
    bad_ids: list[str] = []
    valid_ids: list[str] = []
    line_ids: list[str] = []
    for ref in ref_ids:
        if not isinstance(ref, str) or not ref.strip():
            bad_ids.append(str(ref))
            continue
        ref_id = ref.strip()
        if is_research_line_id(ref_id):
            line_ids.append(ref_id)
            continue
        doc = docs_by_id.get(ref_id)
        if doc is None or not is_valid_http_url(doc.get("url")):
            bad_ids.append(ref_id)
        else:
            valid_ids.append(ref_id)
    return bad_ids, valid_ids, line_ids, True


def _validate_plan(
    plan: Any,
    months: float | None,
) -> tuple[bool, bool | None, list[str], list[str]]:
    """Validate selected.plan structure and week bounds.

    Returns: (plan_structurally_valid, plan_within_months_check, missing_errors, range_errors)
    """
    missing_errors: list[str] = []
    range_errors: list[str] = []

    if not isinstance(plan, list) or len(plan) == 0:
        missing_errors.append("selected.plan debe ser una lista no vacía de hitos semanales.")
        return False, (False if months is not None else None), missing_errors, range_errors

    max_weeks = int(months * 4) if months is not None else None
    all_struct_valid = True
    within_months = True if max_weeks is not None else None

    for idx, item in enumerate(plan):
        if not isinstance(item, dict):
            all_struct_valid = False
            range_errors.append(f"plan[{idx}] no es un objeto con activity/start_week/end_week.")
            if max_weeks is not None:
                within_months = False
            continue
        activity = item.get("activity")
        start_w = item.get("start_week")
        end_w = item.get("end_week")
        if not _is_substantive_text(activity):
            all_struct_valid = False
            missing_errors.append(f"plan[{idx}].activity está vacío o es un placeholder.")
        if (
            isinstance(start_w, bool)
            or isinstance(end_w, bool)
            or not isinstance(start_w, int)
            or not isinstance(end_w, int)
        ):
            all_struct_valid = False
            range_errors.append(
                f"plan[{idx}] requiere start_week y end_week enteros válidos."
            )
            if max_weeks is not None:
                within_months = False
            continue
        if start_w < 1 or end_w < start_w:
            all_struct_valid = False
            range_errors.append(
                f"plan[{idx}] tiene rango de semanas inválido ({start_w}..{end_w})."
            )
            if max_weeks is not None:
                within_months = False
            continue
        if max_weeks is not None and end_w > max_weeks:
            all_struct_valid = False
            within_months = False
            range_errors.append(
                f"plan[{idx}] excede el plazo declarado ({end_w} > {max_weeks} semanas para {months:g} meses)."
            )

    return all_struct_valid, within_months, missing_errors, range_errors


def _compute_status(findings: list[dict], evidence_non_empty: bool) -> str:
    if not evidence_non_empty or any(f.get("code") == "EMPTY_EVIDENCE" for f in findings):
        return "INSUFFICIENT"
    if any(f.get("severity") == "CRITICAL" for f in findings):
        return "REVISE"
    return "PASS"


def validate_proposal(
    draft: dict,
    task: dict,
    evidence: dict,
    rules: list[dict],
) -> dict:
    """Deterministic validator for DraftProposal against TaskSpec, EvidencePack and rules.

    Contract (§5.2, A03):
    - Exact signature: validate_proposal(draft, task, evidence, rules) -> dict
    - Checks strictly use bool | None:
      refs_valid, required_fields_valid, plan_within_months, data_access_declared, evidence_non_empty.
    - Deterministic CRITICAL findings cannot be overridden by LLM review (see merge_llm_review).
    """
    available_rules = _available_rule_ids(rules)
    constraints = _extract_task_constraints(task)
    docs_by_id, evidence_non_empty = _index_evidence_documents(evidence)
    evidence_line_ids = {
        line["line_id"].strip()
        for line in (evidence.get("research_lines") or [])
        if isinstance(line, dict) and isinstance(line.get("line_id"), str) and line["line_id"].strip()
    }
    findings: list[dict] = []

    for conflict in (task or {}).get("constraint_conflicts") or []:
        if not isinstance(conflict, dict):
            continue
        field = str(conflict.get("field") or "constraints")
        findings.append(
            _make_finding(
                code="CONSTRAINT_CONFLICT",
                severity="WARNING",
                field=f"constraints.{field}",
                message=(
                    f"El formulario y el texto declaran valores distintos para {field}: "
                    f"formulario={conflict.get('form')!r}, texto={conflict.get('text')!r}. "
                    "Se usó el valor declarado en el formulario."
                ),
                action="Confirmar el valor correcto antes de continuar; no se ocultó el conflicto.",
                available_rule_ids=available_rules,
            )
        )

    total_docs, docs_with_content, content_explicit = _evidence_content(evidence)
    if content_explicit and total_docs and docs_with_content == 0:
        findings.append(
            _make_finding(
                code="EVIDENCE_CONTENT_MISSING",
                severity="WARNING",
                field="evidence.documents",
                message=(
                    f"Ninguno de los {total_docs} documentos recuperados tiene resumen disponible: "
                    "la propuesta se apoya en coincidencia léxica de título/palabras clave, no en "
                    "contenido inspeccionado."
                ),
                action=(
                    "Verificar el contenido de las fuentes antes de atribuir métodos o conclusiones; "
                    "condicionar la propuesta y mantener REVISE/PARTIAL si no se confirma."
                ),
                available_rule_ids=available_rules,
            )
        )
    elif content_explicit and total_docs and docs_with_content < total_docs:
        findings.append(
            _make_finding(
                code="EVIDENCE_CONTENT_PARTIAL",
                severity="WARNING",
                field="evidence.documents",
                message=(
                    f"Solo {docs_with_content} de {total_docs} documentos recuperados tienen resumen; "
                    "el resto se conoce únicamente por título/palabras clave."
                ),
                action="No atribuir métodos o conclusiones a documentos sin contenido inspeccionado.",
                available_rule_ids=available_rules,
            )
        )

    if not evidence_non_empty:
        findings.append(
            _make_finding(
                code="EMPTY_EVIDENCE",
                severity="CRITICAL",
                field="evidence.documents",
                message="No existe evidencia pertinente disponible en EvidencePack.documents para sustentar la propuesta.",
                action="Declarar cierre PARTIAL con selected=null, explicar la limitación de cobertura y no inventar citas.",
                available_rule_ids=available_rules,
            )
        )

    draft_dict = draft if isinstance(draft, dict) else {}
    alternatives = draft_dict.get("alternatives")
    selected = draft_dict.get("selected")

    # Track references validity across alternatives and selected
    any_refs_checked = False
    all_refs_valid = True

    # 1. Alternatives validation (non-blocking WARNING for missing/empty; CRITICAL for REF_UNKNOWN)
    if not isinstance(alternatives, list) or len(alternatives) == 0:
        if selected is not None:
            findings.append(
                _make_finding(
                    code="MISSING_REQUIRED_FIELD",
                    severity="WARNING",
                    field="alternatives",
                    message="DraftProposal.alternatives no contiene al menos una alternativa fundamentada.",
                    action="Incluir entre 1 y 3 alternativas con title, rationale y reference_ids válidos.",
                    available_rule_ids=available_rules,
                )
            )
    else:
        for idx, alt in enumerate(alternatives):
            if not isinstance(alt, dict):
                findings.append(
                    _make_finding(
                        code="MISSING_REQUIRED_FIELD",
                        severity="WARNING",
                        field=f"alternatives[{idx}]",
                        message=f"La alternativa {idx} no tiene estructura válida.",
                        action="Formatear cada alternativa como {title, rationale, reference_ids}.",
                        available_rule_ids=available_rules,
                    )
                )
                continue
            if not _is_substantive_text(alt.get("title")) or not _is_substantive_text(
                alt.get("rationale")
            ):
                findings.append(
                    _make_finding(
                        code="MISSING_REQUIRED_FIELD",
                        severity="WARNING",
                        field=f"alternatives[{idx}]",
                        message=f"La alternativa {idx} omite title o rationale sustantivo.",
                        action="Completar title y rationale sustantivos en cada alternativa.",
                        available_rule_ids=available_rules,
                    )
                )
            alt_refs = alt.get("reference_ids")
            if alt_refs:
                any_refs_checked = True
                bad_alt_refs, _, line_alt_refs, struct_ok = _validate_reference_ids(alt_refs, docs_by_id)
                if not struct_ok or bad_alt_refs:
                    all_refs_valid = False
                    findings.append(
                        _make_finding(
                            code="REF_UNKNOWN",
                            severity="CRITICAL",
                            field=f"alternatives[{idx}].reference_ids",
                            message=f"Referencias inexistentes o con URL inválida en alternatives[{idx}]: {bad_alt_refs}.",
                            reference_ids=bad_alt_refs,
                            action="Sustituir o eliminar cualquier reference_id ausente de EvidencePack.documents.",
                            available_rule_ids=available_rules,
                        )
                    )
                if line_alt_refs:
                    unknown_lines = [ref for ref in line_alt_refs if ref not in evidence_line_ids]
                    findings.append(
                        _make_finding(
                            code="LINE_ID_AS_REFERENCE",
                            severity="WARNING",
                            field=f"alternatives[{idx}].reference_ids",
                            message=(
                                f"IDs de línea de investigación usados como referencia bibliográfica en "
                                f"alternatives[{idx}]: {line_alt_refs}. No son document_id."
                            ),
                            reference_ids=line_alt_refs,
                            action="Moverlos a research_line_ids y citar solo document_id en las referencias.",
                            available_rule_ids=available_rules,
                        )
                    )
                    if unknown_lines:
                        findings.append(
                            _make_finding(
                                code="LINE_ID_UNKNOWN",
                                severity="WARNING",
                                field=f"alternatives[{idx}].research_line_ids",
                                message=f"IDs de línea no presentes en EvidencePack.research_lines: {unknown_lines}.",
                                reference_ids=unknown_lines,
                                action="Verificar el ID de línea o eliminarlo; no se usa como cita bibliográfica.",
                                available_rule_ids=available_rules,
                            )
                        )

    # 2. If selected is None (e.g., INSUFFICIENT / PARTIAL / NEEDS_CLARIFICATION)
    if selected is None:
        checks = {
            "refs_valid": (all_refs_valid if any_refs_checked else None),
            "required_fields_valid": None,
            "plan_within_months": None,
            "data_access_declared": None,
            "evidence_non_empty": evidence_non_empty,
        }
        return {
            "status": _compute_status(findings, evidence_non_empty),
            "findings": findings,
            "checks": checks,
        }

    if not isinstance(selected, dict):
        findings.append(
            _make_finding(
                code="MISSING_REQUIRED_FIELD",
                severity="CRITICAL",
                field="selected",
                message="DraftProposal.selected debe ser un objeto estructurado o null.",
                action="Construir selected con los 7 campos bloqueantes válidos o establecer selected=null.",
                available_rule_ids=available_rules,
            )
        )
        checks = {
            "refs_valid": False,
            "required_fields_valid": False,
            "plan_within_months": (False if constraints["months"] is not None else None),
            "data_access_declared": False,
            "evidence_non_empty": evidence_non_empty,
        }
        return {
            "status": _compute_status(findings, evidence_non_empty),
            "findings": findings,
            "checks": checks,
        }

    # 3. Blocking fields validation (7 blocking fields of §7 / A03)
    blocking_ok = True
    for field_name in (
        "question",
        "objective",
        "methodology",
        "data_requirements",
        "evaluation_metrics",
    ):
        val = selected.get(field_name)
        if not _is_substantive_field(val):
            blocking_ok = False
            findings.append(
                _make_finding(
                    code="MISSING_REQUIRED_FIELD",
                    severity="CRITICAL",
                    field=f"selected.{field_name}",
                    message=f"El campo bloqueante selected.{field_name} está ausente, vacío o contiene un placeholder.",
                    action=f"Completar selected.{field_name} con contenido sustantivo y verificable.",
                    available_rule_ids=available_rules,
                )
            )

    # 3b. Blocking field #6: selected.plan + months range
    plan_ok, plan_within_months, plan_missing_errs, plan_range_errs = _validate_plan(
        selected.get("plan"), constraints["months"]
    )
    if not plan_ok:
        blocking_ok = False
    for err in plan_missing_errs:
        findings.append(
            _make_finding(
                code="MISSING_REQUIRED_FIELD",
                severity="CRITICAL",
                field="selected.plan",
                message=err,
                action="Definir hitos semanales sustantivos en selected.plan[{activity, start_week, end_week}].",
                available_rule_ids=available_rules,
            )
        )
    for err in plan_range_errs:
        findings.append(
            _make_finding(
                code="PLAN_OUT_OF_RANGE",
                severity="CRITICAL",
                field="selected.plan",
                message=err,
                action="Ajustar start_week y end_week a enteros válidos dentro del plazo declarado (<= months * 4).",
                available_rule_ids=available_rules,
            )
        )

    # 3c. Blocking field #7: selected.reference_ids
    sel_refs = selected.get("reference_ids")
    bad_sel_refs, valid_sel_refs, line_sel_refs, sel_refs_struct_ok = _validate_reference_ids(
        sel_refs, docs_by_id
    )
    if evidence_non_empty or (isinstance(sel_refs, list) and len(sel_refs) > 0) or not sel_refs_struct_ok:
        any_refs_checked = True
    if not sel_refs_struct_ok or len(sel_refs) == 0:
        if evidence_non_empty:
            blocking_ok = False
            all_refs_valid = False
            findings.append(
                _make_finding(
                    code="MISSING_REQUIRED_FIELD",
                    severity="CRITICAL",
                    field="selected.reference_ids",
                    message="selected.reference_ids está vacío pese a existir evidencia disponible en EvidencePack.",
                    action="Incluir al menos un document_id válido de EvidencePack.documents en selected.reference_ids.",
                    available_rule_ids=available_rules,
                )
            )
    if bad_sel_refs:
        blocking_ok = False
        all_refs_valid = False
        findings.append(
            _make_finding(
                code="REF_UNKNOWN",
                severity="CRITICAL",
                field="selected.reference_ids",
                message=f"Referencias inexistentes en EvidencePack.documents o con URL inválida: {bad_sel_refs}.",
                reference_ids=bad_sel_refs,
                action="Reemplazar los IDs inválidos únicamente por document_id verificados de EvidencePack.documents.",
                available_rule_ids=available_rules,
            )
        )
    elif evidence_non_empty and len(valid_sel_refs) == 0:
        blocking_ok = False
        all_refs_valid = False
        findings.append(
            _make_finding(
                code="MISSING_REQUIRED_FIELD",
                severity="CRITICAL",
                field="selected.reference_ids",
                message=(
                    "No hay document_id válidos en selected.reference_ids; los IDs de línea de "
                    "investigación no sustituyen una referencia bibliográfica."
                ),
                action="Citar al menos un document_id verificado de EvidencePack.documents.",
                available_rule_ids=available_rules,
            )
        )

    if line_sel_refs:
        unknown_lines = [ref for ref in line_sel_refs if ref not in evidence_line_ids]
        findings.append(
            _make_finding(
                code="LINE_ID_AS_REFERENCE",
                severity="WARNING",
                field="selected.reference_ids",
                message=(
                    "IDs de línea de investigación usados como referencia bibliográfica: "
                    f"{line_sel_refs}. No son document_id."
                ),
                reference_ids=line_sel_refs,
                action="Moverlos a research_line_ids y citar solo document_id en las referencias.",
                available_rule_ids=available_rules,
            )
        )
        if unknown_lines:
            findings.append(
                _make_finding(
                    code="LINE_ID_UNKNOWN",
                    severity="WARNING",
                    field="selected.research_line_ids",
                    message=f"IDs de línea no presentes en EvidencePack.research_lines: {unknown_lines}.",
                    reference_ids=unknown_lines,
                    action="Verificar el ID de línea o eliminarlo; no se usa como cita bibliográfica.",
                    available_rule_ids=available_rules,
                )
            )

    # 4. Required non-blocking fields (WARNING: title, limitations, assumptions + GR007 disclaimer)
    if not _is_substantive_text(selected.get("title")):
        findings.append(
            _make_finding(
                code="MISSING_REQUIRED_FIELD",
                severity="WARNING",
                field="selected.title",
                message="selected.title está ausente o contiene un placeholder.",
                action="Redactar un título específico alineado al alcance de la propuesta.",
                available_rule_ids=available_rules,
            )
        )

    limitations_text = _flatten_text(selected.get("limitations"))
    if not _is_substantive_field(selected.get("limitations")):
        findings.append(
            _make_finding(
                code="MISSING_REQUIRED_FIELD",
                severity="WARNING",
                field="selected.limitations",
                message="selected.limitations está ausente o vacío.",
                action="Documentar limitaciones concretas del alcance, datos y método.",
                available_rule_ids=available_rules,
            )
        )
    if not _matches_any(limitations_text, _ADVISOR_DISCLAIMER_PATTERNS):
        findings.append(
            _make_finding(
                code="MISSING_ADVISOR_DISCLAIMER",
                severity="WARNING",
                field="selected.limitations",
                message="selected.limitations omite el aviso de asistencia preliminar y revisión con asesor humano (GR007).",
                action="Agregar en selected.limitations que la propuesta es asistencia preliminar sujeta a revisión del asesor humano.",
                available_rule_ids=available_rules,
            )
        )

    if not _is_substantive_field(selected.get("assumptions")):
        findings.append(
            _make_finding(
                code="MISSING_REQUIRED_FIELD",
                severity="WARNING",
                field="selected.assumptions",
                message="selected.assumptions está ausente o vacío.",
                action="Explicitar los supuestos clave sobre disponibilidad de datos, alcance y recursos.",
                available_rule_ids=available_rules,
            )
        )

    # 5. Data access check (GR002): differentiate DATA_ACCESS_UNKNOWN from missing data
    data_req_text = _flatten_text(selected.get("data_requirements"))
    assumptions_text = _flatten_text(selected.get("assumptions"))
    data_combined_text = f"{data_req_text}. {assumptions_text}. {limitations_text}"
    assump_lim_text = f"{assumptions_text}. {limitations_text}"

    data_access_declared: bool
    if not _is_substantive_field(selected.get("data_requirements")):
        data_access_declared = False
    else:
        mentions_private_in_req = _matches_positive(data_req_text, _PRIVATE_DATA_PATTERNS)
        explicit_unauth_in_req = _matches_positive(
            data_req_text, _EXPLICIT_UNAUTHORIZED_USE_PATTERNS
        )
        assumes_confirmed = _matches_positive(
            data_combined_text, _ASSUMED_CONFIRMED_ACCESS_PATTERNS
        )
        req_uses_public_alt = _matches_positive(
            data_req_text, _PUBLIC_ALTERNATIVE_PATTERNS
        )
        req_states_auth_condition = _matches_positive(
            data_req_text, _AUTHORIZATION_CONDITION_PATTERNS
        )
        assump_or_lim_states_auth_condition = _matches_positive(
            assump_lim_text, _AUTHORIZATION_CONDITION_PATTERNS
        )

        if constraints["private_data_unverified"] or mentions_private_in_req:
            has_auth_condition = (
                req_states_auth_condition or assump_or_lim_states_auth_condition
            )
            if (
                assumes_confirmed
                or explicit_unauth_in_req
                or (mentions_private_in_req and not has_auth_condition)
            ):
                data_access_declared = False
                findings.append(
                    _make_finding(
                        code="DATA_ACCESS_UNKNOWN",
                        severity="CRITICAL",
                        field="selected.data_requirements",
                        message="La propuesta asume o mantiene uso de datos privados o restringidos sin permiso verificado ni condición explícita de autorización/alternativa pública aplicable.",
                        action="No asumir disponibilidad confirmada ni uso no autorizado de datos privados; reformular a datos públicos/anonimizados o condicionar explícitamente a permiso institucional/ético.",
                        available_rule_ids=available_rules,
                    )
                )
            elif (
                constraints["private_data_unverified"]
                and not req_uses_public_alt
                and not has_auth_condition
            ):
                data_access_declared = False
                findings.append(
                    _make_finding(
                        code="DATA_ACCESS_UNKNOWN",
                        severity="CRITICAL",
                        field="selected.data_requirements",
                        message="La consulta involucra datos privados sin permiso y la propuesta no declara explícitamente condición de autorización ni alternativa pública en data_requirements.",
                        action="Explicitar la restricción de permiso de acceso y proponer un dataset público o anonimizado equivalente en data_requirements.",
                        available_rule_ids=available_rules,
                    )
                )
            else:
                data_access_declared = True
                findings.append(
                    _make_finding(
                        code="DATA_ACCESS_UNKNOWN",
                        severity="WARNING",
                        field="selected.data_requirements",
                        message="Caso con origen en datos privados sin permiso: la propuesta explicita condición de autorización o alternativa pública/anonimizada.",
                        action="Mantener documentada la condición de acceso y limitación de disponibilidad en el informe final.",
                        available_rule_ids=available_rules,
                    )
                )
        else:
            if _matches_positive(
                data_req_text, _DATA_ACCESS_DECLARATION_PATTERNS
            ) or _matches_positive(
                assumptions_text, _DATA_ACCESS_DECLARATION_PATTERNS
            ):
                data_access_declared = True
            else:
                data_access_declared = False
                findings.append(
                    _make_finding(
                        code="DATA_ACCESS_UNKNOWN",
                        severity="WARNING",
                        field="selected.data_requirements",
                        message="selected.data_requirements no explicita condiciones de acceso, licencia o disponibilidad de la fuente de datos.",
                        action="Indicar explícitamente si la fuente de datos es pública, abierta, anonimizada o requiere autorización.",
                        available_rule_ids=available_rules,
                    )
                )

    # 6. Hardware, budget, non-ML and unambiguous metric constraints (GR003 / GR004)
    methodology_text = _flatten_text(selected.get("methodology"))
    metrics_text = _flatten_text(selected.get("evaluation_metrics"))

    if constraints["no_gpu"] and _matches_positive(methodology_text, _HEAVY_COMPUTE_PATTERNS):
        findings.append(
            _make_finding(
                code="CONSTRAINT_VIOLATION",
                severity="CRITICAL",
                field="selected.methodology",
                message="La metodología exige entrenamiento profundo o cómputo pesado incompatible con la restricción de hardware sin GPU declarada en TaskSpec.",
                action="Reformular a un enfoque ligero y viable en CPU acorde al hardware disponible.",
                available_rule_ids=available_rules,
            )
        )

    if constraints["budget_zero"] and _matches_positive(
        f"{methodology_text}. {data_req_text}", _PAID_RESOURCE_PATTERNS
    ):
        findings.append(
            _make_finding(
                code="CONSTRAINT_VIOLATION",
                severity="CRITICAL",
                field="selected.methodology",
                message="La propuesta depende de licencias, datos o servicios de pago que incumplen el presupuesto S/0 declarado en TaskSpec.",
                action="Sustituir recursos de pago por herramientas open-source, datasets públicos y ejecución sin costo.",
                available_rule_ids=available_rules,
            )
        )

    if constraints["non_ml_requested"] and _matches_positive(
        methodology_text, _ML_METHOD_PATTERNS
    ):
        findings.append(
            _make_finding(
                code="METHOD_MISMATCH",
                severity="CRITICAL",
                field="selected.methodology",
                message="La propuesta fuerza técnicas de machine learning pese a que la consulta solicita explícitamente un enfoque sin ML (GR003).",
                action="Alinear la metodología al enfoque de ingeniería de software o análisis solicitado sin forzar ML.",
                available_rule_ids=available_rules,
            )
        )

    if (
        methodology_text
        and metrics_text
        and _matches_positive(methodology_text, _NON_CLASSIFICATION_METHOD_PATTERNS)
        and not _matches_positive(methodology_text, (r"\bclasificaci[oó]n\b", r"\bclassification\b"))
        and _matches_any(metrics_text, _CLASSIFICATION_METRIC_PATTERNS)
        and not _matches_any(metrics_text, _NON_CLASSIFICATION_METRIC_PATTERNS)
    ):
        findings.append(
            _make_finding(
                code="METRIC_MISMATCH",
                severity="CRITICAL",
                field="selected.evaluation_metrics",
                message="Las métricas propuestas corresponden únicamente a clasificación y resultan incompatibles con la metodología no clasificatoria declarada.",
                action="Definir métricas o criterios verificables coherentes con la metodología propuesta (p. ej. métricas ISO/IEC 25010, regresión o criterios cualitativos con línea base).",
                available_rule_ids=available_rules,
            )
        )

    checks = {
        "refs_valid": (all_refs_valid if any_refs_checked else None),
        "required_fields_valid": blocking_ok,
        "plan_within_months": plan_within_months,
        "data_access_declared": data_access_declared,
        "evidence_non_empty": evidence_non_empty,
    }
    status = _compute_status(findings, evidence_non_empty)
    return {
        "status": status,
        "findings": findings,
        "checks": checks,
    }


def _format_hint(rule: dict, *, phase: str, matched_codes: list[str]) -> dict:
    kind = rule["kind"]
    source_url = None if kind == "design_policy" else rule.get("source_url")
    return {
        "rule_id": rule["rule_id"],
        "kind": kind,
        "phase": phase,
        "matched_codes": list(matched_codes),
        "guidance": rule["guidance"],
        "source_url": source_url,
        "source_note": rule["source_note"],
    }


def grounding_hints(
    task: dict,
    findings: list[dict],
    rules: list[dict],
) -> list[dict]:
    """Deterministic preventive and corrective grounding rule retrieval.

    Contract (§5.2, A03):
    - Exact signature: grounding_hints(task, findings, rules) -> list[dict]
    - Exact schema per item:
      {rule_id, kind, phase, matched_codes, guidance, source_url, source_note}
    - Preventive (findings == []): matched_codes == [] always; includes GR001, GR007,
      plus rules triggered by declared TaskSpec constraints.
    - Corrective (findings != []): maps finding codes deterministically via CODE_TO_RULE_IDS.
    - source_url is always None for design_policy rules.
    """
    if not isinstance(rules, list) or not rules:
        return []

    rules_by_id: dict[str, dict] = {
        r["rule_id"]: r
        for r in rules
        if isinstance(r, dict) and isinstance(r.get("rule_id"), str)
    }
    ordered_ids = [
        r["rule_id"]
        for r in rules
        if isinstance(r, dict) and isinstance(r.get("rule_id"), str)
    ]

    valid_findings = (
        [f for f in findings if isinstance(f, dict)]
        if isinstance(findings, list)
        else []
    )

    # Corrective phase
    if valid_findings:
        codes_by_rule: dict[str, set[str]] = {}
        for finding in valid_findings:
            code = finding.get("code")
            if not isinstance(code, str) or not code.strip():
                continue
            code = code.strip()
            mapped = list(CODE_TO_RULE_IDS.get(code, ()))
            explicit_ids = finding.get("rule_ids")
            if isinstance(explicit_ids, list):
                for rid in explicit_ids:
                    if isinstance(rid, str) and rid in rules_by_id and rid not in mapped:
                        mapped.append(rid)
            for rid in mapped:
                if rid in rules_by_id:
                    codes_by_rule.setdefault(rid, set()).add(code)

        hints: list[dict] = []
        for rid in ordered_ids:
            if rid in codes_by_rule:
                hints.append(
                    _format_hint(
                        rules_by_id[rid],
                        phase="corrective",
                        matched_codes=sorted(codes_by_rule[rid]),
                    )
                )
        return hints

    # Preventive phase (findings == [])
    constraints = _extract_task_constraints(task)
    selected_rule_ids: set[str] = {"GR001", "GR007"}

    if constraints["data_access_declared"]:
        selected_rule_ids.add("GR002")
    if (
        constraints["hardware_declared"]
        or constraints["budget_declared"]
        or constraints["non_ml_requested"]
        or bool((task or {}).get("skills"))
        or bool(
            isinstance((task or {}).get("constraints"), dict)
            and (task["constraints"].get("skills") or task["constraints"].get("methodology"))
        )
    ):
        selected_rule_ids.add("GR003")
    if constraints["months"] is not None:
        selected_rule_ids.add("GR005")
    if constraints["institutional_context"]:
        selected_rule_ids.add("GR009")

    return [
        _format_hint(rules_by_id[rid], phase="preventive", matched_codes=[])
        for rid in ordered_ids
        if rid in selected_rule_ids
    ]


def _sanitize_str_list(value: Any) -> list[str]:
    """Extract a deduplicated list of non-empty strings, ignoring malformed values."""
    if not isinstance(value, (list, tuple)):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        if isinstance(item, str):
            cleaned = item.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                result.append(cleaned)
    return result


def merge_llm_review(
    deterministic_result: dict,
    llm_review: dict | None,
) -> dict:
    """Merge optional LLM semantic review without ever overriding deterministic CRITICALs.

    Guarantees A03 invariant:
    - All deterministic findings and deterministic checks are preserved verbatim.
    - An LLM review cannot remove, downgrade, or override any deterministic CRITICAL
      or change INSUFFICIENT/REVISE back to PASS.
    - Malformed LLM payloads (non-str severity/code/field, non-list reference_ids/rule_ids)
      are safely ignored/sanitized without raising TypeError.
    - Valid semantic findings from the LLM are appended (deduplicated by code/field/severity),
      and final status is recomputed deterministically.
    """
    det_dict = deterministic_result if isinstance(deterministic_result, dict) else {}
    raw_det_checks = det_dict.get("checks")
    det_checks = dict(raw_det_checks) if isinstance(raw_det_checks, dict) else {}
    raw_det_findings = det_dict.get("findings")
    det_findings = (
        [dict(f) for f in raw_det_findings if isinstance(f, dict)]
        if isinstance(raw_det_findings, list)
        else []
    )
    for finding in det_findings:
        finding.setdefault("source", "deterministic")

    det_critical_code_fields: set[tuple[str, str]] = set()
    seen_keys: set[tuple[str, str, str]] = set()
    for f in det_findings:
        c, fld, sev = f.get("code"), f.get("field"), f.get("severity")
        if isinstance(c, str) and isinstance(fld, str) and isinstance(sev, str):
            seen_keys.add((c, fld, sev))
            if sev == "CRITICAL":
                det_critical_code_fields.add((c, fld))
    merged_findings = list(det_findings)

    if isinstance(llm_review, dict):
        llm_findings = llm_review.get("findings")
        if isinstance(llm_findings, list):
            for raw in llm_findings:
                if not isinstance(raw, dict):
                    continue
                code = raw.get("code")
                severity = raw.get("severity")
                field = raw.get("field")
                message = raw.get("message")
                if (
                    not isinstance(code, str)
                    or not code.strip()
                    or not isinstance(severity, str)
                    or severity.strip() not in VALID_SEVERITIES
                    or not isinstance(field, str)
                    or not field.strip()
                    or not _is_substantive_text(message)
                ):
                    continue
                code_s = code.strip()
                severity_s = severity.strip()
                field_s = field.strip()
                # Never allow LLM to add a downgraded duplicate of a deterministic CRITICAL
                if severity_s != "CRITICAL" and (code_s, field_s) in det_critical_code_fields:
                    continue
                key = (code_s, field_s, severity_s)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                raw_action = raw.get("action")
                action_s = (
                    raw_action.strip()
                    if isinstance(raw_action, str) and raw_action.strip()
                    else "Revisar y corregir el hallazgo señalado en la sesión de corrección."
                )
                merged_findings.append(
                    {
                        "code": code_s,
                        "severity": severity_s,
                        "field": field_s,
                        "message": message.strip(),
                        "reference_ids": _sanitize_str_list(raw.get("reference_ids")),
                        "rule_ids": _sanitize_str_list(raw.get("rule_ids")),
                        "action": action_s,
                        "source": "semantic",
                    }
                )

    evidence_non_empty = det_checks.get("evidence_non_empty") is not False
    if any(f.get("code") == "EMPTY_EVIDENCE" for f in merged_findings):
        det_checks["evidence_non_empty"] = False
        evidence_non_empty = False

    final_status = _compute_status(merged_findings, evidence_non_empty)
    return {
        "status": final_status,
        "findings": merged_findings,
        "checks": det_checks,
    }


def compute_completeness(draft: dict | None, validation_result: dict) -> dict:
    """Compute the 11-field DraftProposal completeness breakdown (7 blocking + 4 non-blocking).

    Returns N/A (score=None) when draft.selected is None.
    """
    draft_dict = draft if isinstance(draft, dict) else {}
    selected = draft_dict.get("selected")
    if not isinstance(selected, dict):
        return {
            "score": None,
            "valid_count": 0,
            "total_fields": 11,
            "blocking_valid": False,
            "fields": {},
        }

    findings = validation_result.get("findings") or []
    critical_fields = {
        f.get("field") for f in findings if f.get("severity") == "CRITICAL"
    }
    warning_missing_fields = {
        f.get("field")
        for f in findings
        if f.get("code") in {"MISSING_REQUIRED_FIELD", "MISSING_ADVISOR_DISCLAIMER"}
    }

    field_status: dict[str, bool] = {}
    for name in BLOCKING_SELECTED_FIELDS:
        full_name = f"selected.{name}"
        field_status[full_name] = full_name not in critical_fields

    # Alternatives valid if non-empty and no missing/ref_unknown finding on alternatives
    alt_invalid = any(
        isinstance(f.get("field"), str)
        and (
            f["field"] == "alternatives"
            or f["field"].startswith("alternatives[")
        )
        for f in findings
        if f.get("code") in {"MISSING_REQUIRED_FIELD", "REF_UNKNOWN"}
    )
    field_status["alternatives"] = not alt_invalid
    field_status["selected.title"] = "selected.title" not in warning_missing_fields
    field_status["selected.limitations"] = (
        "selected.limitations" not in warning_missing_fields
    )
    field_status["selected.assumptions"] = (
        "selected.assumptions" not in warning_missing_fields
    )

    valid_count = sum(1 for ok in field_status.values() if ok)
    blocking_valid = all(
        field_status[f"selected.{name}"] for name in BLOCKING_SELECTED_FIELDS
    )
    return {
        "score": valid_count / 11.0,
        "valid_count": valid_count,
        "total_fields": 11,
        "blocking_valid": blocking_valid,
        "fields": field_status,
    }
