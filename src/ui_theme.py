"""Design system for the ThesisAgent desktop UI.

A small, dependency-free layer on top of ttk (``clam`` theme) that gives the
product a coherent academic identity: palette, typography, surfaces, badges,
metric tiles, scrollable regions and rich-text tags. No network, no external
theme package, no paid service.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

UI_FONT = "Segoe UI"
UI_MONO = "Consolas"

UI_BG = "#F2F4F9"
UI_SURFACE = "#FFFFFF"
UI_SURFACE_ALT = "#F8FAFC"
UI_BORDER = "#E2E8F0"
UI_BORDER_STRONG = "#CBD5E1"
UI_TEXT = "#0F172A"
UI_TEXT_MUTED = "#54627A"
UI_TEXT_FAINT = "#6B7A90"
UI_ACCENT = "#1D4ED8"
UI_ACCENT_HOVER = "#1E40AF"
UI_ACCENT_SOFT = "#E8EEFC"
UI_SUCCESS = "#15803D"
UI_SUCCESS_SOFT = "#DCFCE7"
UI_WARNING = "#B45309"
UI_WARNING_SOFT = "#FEF3C7"
UI_DANGER = "#B91C1C"
UI_DANGER_SOFT = "#FEE2E2"
UI_INFO = "#0369A1"
UI_INFO_SOFT = "#E0F2FE"
UI_NEUTRAL_SOFT = "#EEF2F7"

FONT_BODY = (UI_FONT, 10)
FONT_SMALL = (UI_FONT, 9)
FONT_SMALL_BOLD = (UI_FONT, 9, "bold")
FONT_BOLD = (UI_FONT, 10, "bold")
FONT_H2 = (UI_FONT, 12, "bold")
FONT_H1 = (UI_FONT, 17, "bold")
FONT_TITLE = (UI_FONT, 13, "bold")
FONT_METRIC = (UI_FONT, 20, "bold")
FONT_BRAND = (UI_FONT, 15, "bold")

BADGE_COLORS = {
    "info": (UI_INFO, UI_INFO_SOFT),
    "success": (UI_SUCCESS, UI_SUCCESS_SOFT),
    "warning": (UI_WARNING, UI_WARNING_SOFT),
    "danger": (UI_DANGER, UI_DANGER_SOFT),
    "accent": (UI_ACCENT, UI_ACCENT_SOFT),
    "neutral": (UI_TEXT_MUTED, UI_NEUTRAL_SOFT),
}


def configure_styles(root) -> ttk.Style:
    """Install the clam-based theme and the product's named ttk styles."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", font=FONT_BODY, background=UI_BG, foreground=UI_TEXT)
    style.configure("TFrame", background=UI_BG)
    style.configure("App.TFrame", background=UI_BG)
    style.configure("Surface.TFrame", background=UI_SURFACE)
    style.configure("Header.TFrame", background=UI_SURFACE)
    style.configure("Sidebar.TFrame", background=UI_BG)
    style.configure("TLabel", background=UI_BG, foreground=UI_TEXT, font=FONT_BODY)
    style.configure("Card.TLabel", background=UI_SURFACE)
    style.configure("Muted.TLabel", background=UI_BG, foreground=UI_TEXT_MUTED)
    style.configure("MutedCard.TLabel", background=UI_SURFACE, foreground=UI_TEXT_MUTED)

    style.configure(
        "TButton",
        font=FONT_BODY,
        padding=(12, 8),
        background=UI_SURFACE,
        foreground=UI_TEXT,
        bordercolor=UI_BORDER_STRONG,
        focusthickness=0,
        relief="flat",
    )
    style.map(
        "TButton",
        background=[("active", UI_SURFACE_ALT), ("disabled", UI_NEUTRAL_SOFT)],
        foreground=[("disabled", UI_TEXT_FAINT)],
    )
    style.configure(
        "Primary.TButton",
        font=FONT_BOLD,
        padding=(14, 10),
        background=UI_ACCENT,
        foreground="#FFFFFF",
        bordercolor=UI_ACCENT,
    )
    style.map(
        "Primary.TButton",
        background=[("active", UI_ACCENT_HOVER), ("disabled", "#93A7D8")],
        foreground=[("disabled", "#F1F5FF")],
    )
    style.configure(
        "Secondary.TButton",
        font=FONT_BOLD,
        padding=(14, 9),
        background=UI_SURFACE,
        foreground=UI_ACCENT,
        bordercolor=UI_ACCENT,
    )
    style.map("Secondary.TButton", background=[("active", UI_ACCENT_SOFT), ("disabled", UI_NEUTRAL_SOFT)],
              foreground=[("disabled", UI_TEXT_FAINT)])
    style.configure(
        "Ghost.TButton",
        padding=(10, 6),
        background=UI_BG,
        foreground=UI_TEXT_MUTED,
        bordercolor=UI_BG,
        relief="flat",
    )
    style.map("Ghost.TButton", background=[("active", UI_NEUTRAL_SOFT)])

    style.configure("TCheckbutton", background=UI_SURFACE, foreground=UI_TEXT, font=FONT_BODY)
    style.map("TCheckbutton", background=[("active", UI_SURFACE)])
    style.configure("Card.TCheckbutton", background=UI_SURFACE, foreground=UI_TEXT, font=FONT_BODY)
    style.map("Card.TCheckbutton", background=[("active", UI_SURFACE)])
    style.configure("BG.TCheckbutton", background=UI_BG, foreground=UI_TEXT, font=FONT_BODY)
    style.map("BG.TCheckbutton", background=[("active", UI_BG)])

    style.configure(
        "TEntry",
        fieldbackground=UI_SURFACE,
        foreground=UI_TEXT,
        bordercolor=UI_BORDER_STRONG,
        padding=(8, 6),
    )
    style.configure(
        "TCombobox",
        fieldbackground=UI_SURFACE,
        background=UI_SURFACE,
        foreground=UI_TEXT,
        bordercolor=UI_BORDER_STRONG,
        arrowcolor=UI_TEXT_MUTED,
        padding=(8, 5),
    )
    style.map("TCombobox", fieldbackground=[("readonly", UI_SURFACE)])

    style.configure(
        "Treeview",
        background=UI_SURFACE,
        fieldbackground=UI_SURFACE,
        foreground=UI_TEXT,
        rowheight=30,
        font=FONT_BODY,
        bordercolor=UI_BORDER,
    )
    style.configure("Treeview.Heading", font=FONT_SMALL_BOLD, foreground=UI_TEXT_MUTED, background=UI_SURFACE_ALT)
    style.map("Treeview", background=[("selected", UI_ACCENT_SOFT)], foreground=[("selected", UI_TEXT)])

    style.configure("TNotebook", background=UI_BG, borderwidth=0, tabmargins=(0, 4, 0, 0))
    style.configure("TNotebook.Tab", font=(UI_FONT, 8, "bold"), padding=(7, 6), background=UI_BG, foreground=UI_TEXT_MUTED)
    style.map(
        "TNotebook.Tab",
        background=[("selected", UI_SURFACE)],
        foreground=[("selected", UI_ACCENT)],
    )
    style.configure(
        "Horizontal.TProgressbar",
        troughcolor=UI_BORDER,
        background=UI_ACCENT,
        bordercolor=UI_BORDER,
        lightcolor=UI_ACCENT,
        darkcolor=UI_ACCENT,
    )
    return style


def surface(parent, *, padding: int = 16, bg: str = UI_SURFACE, border: str = UI_BORDER, **kw):
    """A white card with a subtle 1px border (tk.Frame for exact colors)."""
    outer = tk.Frame(parent, bg=bg, highlightbackground=border, highlightcolor=border,
                     highlightthickness=1, bd=0, **kw)
    inner = tk.Frame(outer, bg=bg, bd=0)
    inner.pack(fill="both", expand=True, padx=padding, pady=padding)
    outer.inner = inner  # type: ignore[attr-defined]
    return outer


def label(parent, text: str = "", *, font=FONT_BODY, fg=UI_TEXT, bg=UI_SURFACE, **kw):
    kw.setdefault("anchor", "w")
    kw.setdefault("justify", "left")
    return tk.Label(parent, text=text, font=font, fg=fg, bg=bg, **kw)


def badge(parent, text: str, kind: str = "info", *, bg: str = UI_SURFACE):
    fg, soft = BADGE_COLORS.get(kind, BADGE_COLORS["neutral"])
    return tk.Label(parent, text=text, bg=soft, fg=fg, font=FONT_SMALL_BOLD,
                    padx=10, pady=3, anchor="center")


def icon_chip(parent, glyph: str, kind: str = "accent", *, size: int = 34):
    fg, soft = BADGE_COLORS.get(kind, BADGE_COLORS["accent"])
    return tk.Label(parent, text=glyph, bg=soft, fg=fg, font=(UI_FONT, size // 2, "bold"),
                    width=2, height=1, anchor="center")


def divider(parent, *, bg: str = UI_SURFACE, pady: int = 10, color: str = UI_BORDER):
    line = tk.Frame(parent, bg=color, height=1, bd=0)
    line.pack(fill="x", pady=pady)
    return line


def section_header(parent, title: str, subtitle: str | None = None, *, bg: str = UI_SURFACE):
    holder = tk.Frame(parent, bg=bg)
    label(holder, title, font=FONT_H2, bg=bg).pack(anchor="w")
    if subtitle:
        label(holder, subtitle, font=FONT_SMALL, fg=UI_TEXT_MUTED, bg=bg,
              wraplength=560, justify="left").pack(anchor="w", pady=(2, 0))
    return holder


def metric_card(parent, caption: str, value: str, hint: str = "", *, accent: str = UI_ACCENT):
    """A compact metric tile with a real value and an optional caveat."""
    card = surface(parent, padding=12)
    inner = card.inner
    tk.Frame(inner, bg=accent, height=3, width=32).pack(anchor="w", pady=(0, 8))
    label(inner, caption.upper(), font=FONT_SMALL_BOLD, fg=UI_TEXT_MUTED).pack(anchor="w")
    value_label = label(inner, value, font=FONT_METRIC, fg=UI_TEXT)
    value_label.pack(anchor="w", pady=(2, 0))
    if hint:
        label(inner, hint, font=FONT_SMALL, fg=UI_TEXT_FAINT,
              wraplength=160, justify="left").pack(anchor="w", pady=(2, 0))
    card.value_label = value_label  # type: ignore[attr-defined]
    return card


def scrollable(parent, *, bg: str = UI_BG):
    """Vertical scroll region; returns (canvas, inner_frame)."""
    canvas = tk.Canvas(parent, bg=bg, highlightthickness=0, bd=0)
    bar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
    inner = tk.Frame(canvas, bg=bg, bd=0)
    window = canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=bar.set)

    def _fit(_event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def _width(event):
        canvas.itemconfigure(window, width=event.width)

    inner.bind("<Configure>", _fit)
    canvas.bind("<Configure>", _width)

    def _wheel(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _bind(_event):
        canvas.bind_all("<MouseWheel>", _wheel)

    def _unbind(_event):
        canvas.unbind_all("<MouseWheel>")

    canvas.bind("<Enter>", _bind)
    canvas.bind("<Leave>", _unbind)
    canvas.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    return canvas, inner


def rich_text(parent, *, height: int = 10, bg: str = UI_SURFACE, fg: str = UI_TEXT) -> tk.Text:
    """Read-only, tagged, scrollable text surface for long-form content."""
    holder = tk.Frame(parent, bg=bg, bd=0)
    text = tk.Text(holder, wrap="word", height=height, width=1, bd=0, relief="flat", bg=bg, fg=fg,
                   font=FONT_BODY, padx=12, pady=10, insertwidth=0, highlightthickness=0)
    bar = ttk.Scrollbar(holder, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=bar.set)
    text.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    configure_text_tags(text, bg=bg, fg=fg)
    text.configure(state="disabled")
    holder.pack(fill="both", expand=True)
    return text


def configure_text_tags(text: tk.Text, *, bg: str = UI_SURFACE, fg: str = UI_TEXT) -> None:
    tags = {
        "h1": {"font": (UI_FONT, 16, "bold"), "foreground": fg, "spacing1": 2, "spacing3": 8},
        "h2": {"font": FONT_TITLE, "foreground": fg, "spacing1": 12, "spacing3": 6},
        "h3": {"font": FONT_H2, "foreground": fg, "spacing1": 8, "spacing3": 4},
        "label": {"font": FONT_SMALL_BOLD, "foreground": UI_TEXT_MUTED, "spacing1": 8, "spacing3": 2},
        "body": {"font": FONT_BODY, "foreground": fg, "spacing3": 3},
        "muted": {"font": FONT_SMALL, "foreground": UI_TEXT_MUTED, "spacing3": 2},
        "faint": {"font": FONT_SMALL, "foreground": UI_TEXT_FAINT},
        "bullet": {"font": FONT_BODY, "foreground": fg, "lmargin1": 18, "lmargin2": 18, "spacing3": 3},
        "success": {"font": FONT_BOLD, "foreground": UI_SUCCESS},
        "warning": {"font": FONT_BOLD, "foreground": UI_WARNING},
        "danger": {"font": FONT_BOLD, "foreground": UI_DANGER},
        "info": {"font": FONT_BOLD, "foreground": UI_INFO},
        "mono": {"font": (UI_MONO, 9), "foreground": fg, "background": UI_SURFACE_ALT},
        "rule": {"background": UI_BORDER},
    }
    for name, config in tags.items():
        text.tag_configure(name, **config)


def status_kind(status: str | None) -> str:
    return {
        "SUCCESS": "success",
        "PASS": "success",
        "PARTIAL": "warning",
        "REVISE": "warning",
        "INSUFFICIENT": "warning",
        "NEEDS_CLARIFICATION": "info",
        "FAILED": "danger",
        "error": "danger",
    }.get(str(status or "").upper(), "neutral")
