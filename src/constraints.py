"""Deterministic normalization of explicit TaskSpec constraints.

The TaskSpecifier is an LLM: it may restate explicit constraints in prose but
leave the structured fields empty. This module merges, in order of authority:

1. the student's form fields (declared),
2. explicit patterns in the student's own query text (declared),
3. explicit patterns in the model's scope restatement (declared text),
4. unknown (never invented).

It preserves ``budget=0`` as a valid value, records the source of every field
and reports form/text conflicts without silently choosing a hidden value.
"""

from __future__ import annotations

import re
from typing import Any

CONSTRAINT_FIELDS = ("months", "budget", "data_access", "data_constraints", "hardware", "skills")

_MONTHS_RE = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(?:mes(?:es)?|months?)\b", re.IGNORECASE)
_BUDGET_ZERO_RE = re.compile(
    r"(?:s/\s*(?<![\d,])0(?:[.,]00)?(?![\d,]|\.\d)"
    r"|(?:presupuesto|coste|costo|budget)[^\n.;]{0,25}?(?:s/\s*)?(?<![\d,])0(?:[.,]00)?(?![\d,]|\.\d)"
    r"|(?:presupuesto|coste|costo)\s+cero)",
    re.IGNORECASE,
)
_BUDGET_AMOUNT_RE = re.compile(
    r"(?:s/|presupuesto(?:\s+de)?|coste(?:\s+de)?|costo(?:\s+de)?)\s*(\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)
_PUBLIC_DATA_RE = re.compile(
    r"(?:datos|fuentes)\s+p[úu]blic(?:os|as)(?:\s+abiert[oa]s)?|open\s*data|datos\s+abiertos",
    re.IGNORECASE,
)
_PRIVATE_DATA_RE = re.compile(
    r"datos\s+(?:privados|personales|sensibles)|con\s+permiso\s+declarado|sin\s+permiso",
    re.IGNORECASE,
)
_ANON_DATA_RE = re.compile(
    r"datos\s+anonimiz(?:ados|adas)|sin\s+datos\s+personales", re.IGNORECASE
)
_NO_GPU_RE = re.compile(r"sin\s+(?:gpu|tarjeta\s+gr[áa]fica)|cpu\s+only", re.IGNORECASE)


def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    return value


def _number(raw: str) -> int | float | None:
    try:
        number = float(raw.replace(",", "."))
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    return int(number) if number.is_integer() else number


def _months_from(text: str) -> int | float | None:
    match = _MONTHS_RE.search(text or "")
    return _number(match.group(1)) if match else None


def _budget_from(text: str) -> int | float | None:
    text = text or ""
    if _BUDGET_ZERO_RE.search(text):
        return 0
    match = _BUDGET_AMOUNT_RE.search(text)
    return _number(match.group(1)) if match else None


def extract_declared(text: str) -> dict[str, Any]:
    """Return only constraints explicitly present in ``text``; no inference."""
    text = text or ""
    data_constraints: list[str] = []
    data_access = None
    if _PUBLIC_DATA_RE.search(text):
        data_access = "Solo fuentes públicas"
        data_constraints.append("Solo datos públicos")
    elif _PRIVATE_DATA_RE.search(text):
        data_access = "Datos privados o con permiso declarado"
    if _ANON_DATA_RE.search(text):
        data_constraints.append("Datos anonimizados")
    hardware = "Sin GPU dedicada" if _NO_GPU_RE.search(text) else None
    return {
        "months": _months_from(text),
        "budget": _budget_from(text),
        "data_access": data_access,
        "data_constraints": data_constraints,
        "hardware": hardware,
        "skills": [],
    }


def _text_constraints(request: dict, task: dict) -> tuple[dict[str, Any], dict[str, str]]:
    query = extract_declared(str(request.get("query") or ""))
    scope = extract_declared(str(task.get("scope") or ""))
    merged: dict[str, Any] = {}
    sources: dict[str, str] = {}
    for field in ("months", "budget", "data_access", "hardware"):
        if query[field] is not None:
            merged[field] = query[field]
            sources[field] = "texto"
        elif scope[field] is not None:
            merged[field] = scope[field]
            sources[field] = "inferido (alcance)"
        else:
            merged[field] = None
    data_constraints: list[str] = []
    for item in list(query["data_constraints"]) + list(scope["data_constraints"]):
        if item and item not in data_constraints:
            data_constraints.append(item)
    merged["data_constraints"] = data_constraints
    merged["skills"] = []
    if query["data_constraints"]:
        sources["data_constraints"] = "texto"
    elif scope["data_constraints"]:
        sources["data_constraints"] = "inferido (alcance)"
    else:
        sources["data_constraints"] = "desconocido"
    return merged, sources


def normalize_constraints(
    request: dict | None, task: dict | None = None
) -> tuple[dict[str, Any], dict[str, str], list[dict[str, Any]]]:
    """Merge declared constraints and return ``(constraints, sources, conflicts)``."""
    request = request if isinstance(request, dict) else {}
    task = task if isinstance(task, dict) else {}
    form = {field: _clean(request.get(field)) for field in CONSTRAINT_FIELDS}
    form["data_constraints"] = [
        item for item in (request.get("data_constraints") or []) if isinstance(item, str) and item.strip()
    ]
    form["skills"] = [
        item for item in (request.get("skills") or []) if isinstance(item, str) and item.strip()
    ]
    text, text_sources = _text_constraints(request, task)

    result: dict[str, Any] = {}
    sources: dict[str, str] = {}
    conflicts: list[dict[str, Any]] = []

    for field in ("months", "budget", "data_access", "hardware"):
        form_value = form[field]
        text_value = text[field]
        if form_value is not None and text_value is not None:
            same = str(form_value).strip().lower() == str(text_value).strip().lower()
            result[field] = form_value
            sources[field] = "formulario+texto" if same else "formulario"
            if not same:
                conflicts.append({"field": field, "form": form_value, "text": text_value})
        elif form_value is not None:
            result[field] = form_value
            sources[field] = "formulario"
        elif text_value is not None:
            result[field] = text_value
            sources[field] = text_sources[field]
        else:
            result[field] = None
            sources[field] = "desconocido"

    merged_constraints: list[str] = []
    for item in form["data_constraints"] + text["data_constraints"]:
        if item and item not in merged_constraints:
            merged_constraints.append(item)
    result["data_constraints"] = merged_constraints
    if form["data_constraints"] and text["data_constraints"]:
        sources["data_constraints"] = "formulario+texto"
    elif form["data_constraints"]:
        sources["data_constraints"] = "formulario"
    elif text["data_constraints"]:
        sources["data_constraints"] = text_sources["data_constraints"]
    else:
        sources["data_constraints"] = "desconocido"

    return result, sources, conflicts


def apply_constraints(task: dict, request: dict | None) -> dict:
    """Attach normalized constraints and provenance to a TaskSpec in place."""
    constraints, sources, conflicts = normalize_constraints(request, task)
    task["constraints"] = constraints
    task["constraint_sources"] = sources
    task["constraint_conflicts"] = conflicts
    return task
