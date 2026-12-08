"""Canvas charts for the ThesisAgent UI.

Every value comes from the current ``RunResult``/``EvidencePack``. The only
chart shipped is the lexical score ranking plus a corpus-coverage bar; both
are explicitly labelled as lexical similarity, never as scientific relevance or
confidence.
"""

from __future__ import annotations

import tkinter as tk

from src.ui_theme import (
    FONT_BODY,
    FONT_SMALL,
    FONT_SMALL_BOLD,
    UI_ACCENT,
    UI_BORDER,
    UI_BORDER_STRONG,
    UI_SURFACE,
    UI_TEXT,
    UI_TEXT_FAINT,
    UI_TEXT_MUTED,
)

BAR_COLORS = ("#1D4ED8", "#2563EB", "#3B82F6", "#60A5FA", "#93C5FD")


def _clamp(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, number))


def _truncate(text: str, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class ScoreBarChart(tk.Canvas):
    """Horizontal bars for the top retrieved documents' lexical scores (0..1)."""

    def __init__(self, parent, *, bg: str = UI_SURFACE, height: int = 236):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, height=height)
        self._documents: list[dict] = []
        self._bg = bg
        self.bind("<Configure>", lambda _event: self._redraw())

    def render(self, documents) -> None:
        self._documents = [doc for doc in (documents or []) if isinstance(doc, dict)][:5]
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), 360)
        left, right = 6, 70
        top = 8
        row_h = 42
        usable = max(width - left - right, 80)
        docs = self._documents
        if not docs:
            self.create_text(left, top + 12, anchor="w", text="Sin documentos recuperados para esta consulta.",
                             font=FONT_SMALL, fill=UI_TEXT_MUTED)
            return
        # axis ticks
        for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
            x = left + usable * tick
            self.create_line(x, top, x, top + row_h * len(docs) - 8, fill=UI_BORDER, dash=(2, 4))
            self.create_text(x, top + row_h * len(docs) - 2, anchor="n", text=f"{tick:.2f}",
                             font=(FONT_SMALL[0], 8), fill=UI_TEXT_FAINT)
        for index, doc in enumerate(docs):
            y = top + index * row_h
            title = _truncate(doc.get("title") or doc.get("document_id") or "Documento", 64)
            self.create_text(left, y, anchor="nw", text=title, font=FONT_SMALL, fill=UI_TEXT)
            score = _clamp(doc.get("score"))
            bar_y = y + 17
            self.create_rectangle(left, bar_y, left + usable, bar_y + 9,
                                  fill="#EEF2F7", outline=UI_BORDER)
            self.create_rectangle(left, bar_y, left + max(usable * score, 2), bar_y + 9,
                                  fill=BAR_COLORS[min(index, len(BAR_COLORS) - 1)], outline="")
            value = doc.get("score")
            shown = "—" if value is None else f"{score:.3f}"
            self.create_text(left + usable + 8, bar_y + 4, anchor="w", text=shown,
                             font=FONT_SMALL_BOLD, fill=UI_TEXT_MUTED)


class CoverageBar(tk.Canvas):
    """One honest ratio: documents matching the query out of the frozen corpus."""

    def __init__(self, parent, *, bg: str = UI_SURFACE, height: int = 58):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, height=height)
        self._matched: int | None = None
        self._total: int | None = None
        self._bg = bg
        self.bind("<Configure>", lambda _event: self._redraw())

    def render(self, matched, total) -> None:
        self._matched = matched if isinstance(matched, int) else None
        self._total = total if isinstance(total, int) and total > 0 else None
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), 320)
        left, right = 6, 10
        usable = max(width - left - right, 80)
        if self._total is None:
            self.create_text(left, 8, anchor="nw", text="Cobertura léxica no informada.",
                             font=FONT_SMALL, fill=UI_TEXT_MUTED)
            return
        matched = self._matched if isinstance(self._matched, int) else 0
        ratio = max(0.0, min(1.0, matched / self._total))
        self.create_text(left, 4, anchor="nw",
                         text=f"Documentos que coinciden con la consulta: {matched} de {self._total}",
                         font=FONT_SMALL_BOLD, fill=UI_TEXT)
        y = 26
        self.create_rectangle(left, y, left + usable, y + 12, fill="#EEF2F7", outline=UI_BORDER)
        self.create_rectangle(left, y, left + max(usable * ratio, 2), y + 12,
                              fill=UI_ACCENT, outline="")
        self.create_text(left + usable, y + 16, anchor="e", text=f"{ratio * 100:.1f}% de la colección",
                         font=FONT_SMALL, fill=UI_TEXT_MUTED)
