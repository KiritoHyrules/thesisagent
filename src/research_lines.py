"""Single validated loader for the preliminary FIIS research lines (R17).

The inventory is *preliminary context*, never a citable document and never
official recognition. ``line_id`` is deliberately a different namespace from
``document_id`` so the validator cannot admit it as an authorized reference.
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

COLUMNS = ("line_id", "name", "institution", "scope", "status", "source_url", "retrieved_at")
PRELIMINARY_STATUS = "preliminary"
MAX_LINES = 50


class ResearchLinesError(ValueError):
    """The research-lines inventory is missing, malformed or not authorized."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _text(row: dict, key: str) -> str:
    value = row.get(key)
    return value.strip() if isinstance(value, str) else ""


def _validate_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def load_research_inventory(path: str | Path) -> list[dict[str, str]]:
    """Return the validated preliminary lines, or raise with a stable reason code."""
    lines_path = Path(path)
    if not lines_path.is_file():
        raise ResearchLinesError("missing_file")
    with lines_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ResearchLinesError("invalid_header")
        rows = list(reader)
    if not rows:
        raise ResearchLinesError("empty_inventory")
    if len(rows) > MAX_LINES:
        raise ResearchLinesError("too_many_lines")
    seen: set[str] = set()
    inventory: list[dict[str, str]] = []
    for row in rows:
        clean = {column: _text(row, column) for column in COLUMNS}
        if not all(clean[column] for column in ("line_id", "name", "institution", "scope", "source_url", "retrieved_at")):
            raise ResearchLinesError("missing_essential_field")
        if not clean["line_id"].startswith("L") or len(clean["line_id"]) < 9:
            raise ResearchLinesError("invalid_line_id")
        if clean["line_id"] in seen:
            raise ResearchLinesError("duplicate_line_id")
        seen.add(clean["line_id"])
        if clean["status"] != PRELIMINARY_STATUS:
            raise ResearchLinesError("invalid_status")
        if not _validate_url(clean["source_url"]):
            raise ResearchLinesError("invalid_source_url")
        try:
            datetime.fromisoformat(clean["retrieved_at"].replace("Z", "+00:00"))
        except ValueError:
            raise ResearchLinesError("invalid_retrieved_at") from None
        inventory.append(clean)
    return inventory
