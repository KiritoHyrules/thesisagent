"""Stable identifier helpers shared by validation, reporting and the UI.

The corpus uses two different namespaces:

* ``document_id`` — bibliographic documents (``D...``);
* ``line_id`` — preliminary FIIS research lines (``L...``).

They are never interchangeable: a line ID is context, not a bibliographic
reference. Keeping the distinction explicit prevents ``REF_UNKNOWN`` from
treating a line as a missing document while preserving strict document checks.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

_DOCUMENT_ID_PATTERN = re.compile(r"^D(?:[0-9]{4,}|[0-9a-fA-F]{8,})$")
_LINE_ID_PATTERN = re.compile(r"^L[0-9a-fA-F]{6,}$")


def is_document_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_DOCUMENT_ID_PATTERN.match(value.strip()))


def is_research_line_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_LINE_ID_PATTERN.match(value.strip()))


def split_reference_ids(values: Iterable[Any]) -> tuple[list[str], list[str]]:
    """Return ``(document_ids, line_ids)`` preserving order and discarding blanks."""
    documents: list[str] = []
    lines: list[str] = []
    for value in values or []:
        if not isinstance(value, str) or not value.strip():
            continue
        item = value.strip()
        if is_research_line_id(item):
            if item not in lines:
                lines.append(item)
        elif is_document_id(item):
            if item not in documents:
                documents.append(item)
    return documents, lines
