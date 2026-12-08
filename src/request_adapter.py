"""Shared request construction and validation for the CLI and GUI adapters (CF-02.2).

The adapter is the only place that turns user-provided values into the dict that
`run_pipeline` consumes. It never calls a provider: invalid input is rejected
before any network operation. Structured fields are only copied, never inferred
from the free text.
"""

from __future__ import annotations

import math
import re
import uuid
from typing import Any

MAX_QUERY_CHARS = 8000
MAX_QUERY_BYTES = 16 * 1024
MAX_FIELD_CHARS = 2000
MAX_LIST_ITEMS = 20
MAX_ITEM_CHARS = 300
MAX_REQUEST_ID_CHARS = 64

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class RequestValidationError(ValueError):
    """A user-provided field cannot enter the pipeline contract."""

    def __init__(self, field: str, message: str):
        super().__init__(f"{field}: {message}")
        self.field = field
        self.message = message


def _optional_text(value: Any, field: str, *, max_chars: int = MAX_FIELD_CHARS) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise RequestValidationError(field, "debe ser texto")
    text = value.strip()
    if not text:
        return None
    if len(text) > max_chars:
        raise RequestValidationError(field, f"no debe superar {max_chars} caracteres")
    return text


def _string_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raise RequestValidationError(field, "debe ser una lista de textos")
    if not isinstance(value, (list, tuple)):
        raise RequestValidationError(field, "debe ser una lista de textos")
    items: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise RequestValidationError(field, "cada elemento debe ser texto")
        text = raw.strip()
        if not text:
            continue
        if len(text) > MAX_ITEM_CHARS:
            raise RequestValidationError(field, f"cada elemento debe tener hasta {MAX_ITEM_CHARS} caracteres")
        items.append(text)
    if len(items) > MAX_LIST_ITEMS:
        raise RequestValidationError(field, f"admite hasta {MAX_LIST_ITEMS} elementos")
    return items


def _positive_months(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise RequestValidationError("months", "debe ser un entero positivo o quedar vacío")
    if isinstance(value, int):
        months = value
    elif isinstance(value, str) and value.strip().isdigit():
        months = int(value.strip())
    else:
        raise RequestValidationError("months", "debe ser un entero positivo o quedar vacío")
    if months <= 0:
        raise RequestValidationError("months", "debe ser mayor que cero")
    return months


def _non_negative_budget(value: Any) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RequestValidationError("budget", "debe ser un número no negativo o quedar vacío")
    if not math.isfinite(value):
        raise RequestValidationError("budget", "debe ser un número finito")
    if value < 0:
        raise RequestValidationError("budget", "no debe ser negativo")
    return value


def _request_id(value: Any) -> str:
    if value is None:
        return uuid.uuid4().hex
    if not isinstance(value, str):
        raise RequestValidationError("request_id", "debe ser texto")
    candidate = value.strip()
    if not candidate or len(candidate) > MAX_REQUEST_ID_CHARS or not _REQUEST_ID_RE.match(candidate):
        raise RequestValidationError(
            "request_id", "usa solo letras, dígitos, punto, guion o guion bajo (máximo 64 caracteres)"
        )
    return candidate


def build_request(
    query: Any,
    *,
    career: Any = None,
    skills: Any = None,
    months: Any = None,
    budget: Any = None,
    hardware: Any = None,
    data_constraints: Any = None,
    data_access: Any = None,
    request_id: Any = None,
) -> dict:
    """Build the validated request dict shared by every entry point."""
    if not isinstance(query, str) or not query.strip():
        raise RequestValidationError("query", "describe el interés de investigación")
    if len(query) > MAX_QUERY_CHARS:
        raise RequestValidationError("query", f"no debe superar {MAX_QUERY_CHARS} caracteres")
    if len(query.encode("utf-8")) > MAX_QUERY_BYTES:
        raise RequestValidationError("query", "no debe superar 16 KiB en UTF-8")
    return {
        "request_id": _request_id(request_id),
        "query": query,
        "career": _optional_text(career, "career"),
        "skills": _string_list(skills, "skills"),
        "months": _positive_months(months),
        "budget": _non_negative_budget(budget),
        "hardware": _optional_text(hardware, "hardware"),
        "data_constraints": _string_list(data_constraints, "data_constraints"),
        "data_access": _optional_text(data_access, "data_access"),
    }
