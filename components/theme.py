"""Shared look and feel. All text that can come from a file is HTML-escaped here."""

from __future__ import annotations

from html import escape

import streamlit as st

from config import Palette as P
from core.models import Issue, Severity

CSS = f"""
<style>
.block-container {{ max-width: 1280px; padding-top: 3.2rem; padding-bottom: 4rem; }}
h1, h2, h3 {{ letter-spacing: -0.015em; }}
.gx-head {{ margin-bottom: 1.1rem; }}
.gx-head h1 {{ font-size: 1.85rem; font-weight: 650; margin: 0; padding: 0; color: {P.INK}; }}
.gx-head p {{ color: {P.MUTED}; margin: .35rem 0 0; font-size: .95rem; max-width: 72ch; }}
.gx-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: .8rem; margin: .2rem 0 1.2rem; }}
.gx-card {{ background: {P.SURFACE}; border: 1px solid {P.BORDER}; border-radius: 10px;
  padding: .95rem 1.05rem; min-width: 0; }}
.gx-card .l {{ color: {P.MUTED}; font-size: .8rem; }}
.gx-card .v {{ color: {P.INK}; font-size: 1.6rem; font-weight: 620; line-height: 1.3;
  margin-top: .15rem; }}
.gx-card .n {{ color: {P.MUTED}; font-size: .8rem; margin-top: .2rem; overflow-wrap: anywhere; }}
.gx-title {{ font-size: 1.02rem; font-weight: 620; color: {P.INK}; margin: .5rem 0 0; }}
.gx-sub {{ color: {P.MUTED}; font-size: .85rem; margin: .1rem 0 .5rem; max-width: 80ch; }}
.gx-note {{ border: 1px solid {P.BORDER}; background: {P.SURFACE}; border-radius: 8px;
  padding: .6rem .85rem; margin: .35rem 0; font-size: .88rem; color: {P.INK};
  overflow-wrap: anywhere; }}
.gx-note b {{ font-weight: 620; }}
.gx-note span {{ color: {P.MUTED}; }}
.gx-bar {{ display: flex; gap: 2px; height: 28px; margin: .35rem 0 .5rem; }}
.gx-bar div {{ border-radius: 4px; min-width: 3px; font-size: .78rem; line-height: 28px;
  padding-left: 0; white-space: nowrap; color: #fff; }}
.gx-legend {{ display: flex; flex-wrap: wrap; gap: .3rem 1.1rem; color: {P.MUTED};
  font-size: .82rem; margin-bottom: .8rem; }}
.gx-legend i {{ display: inline-block; width: 9px; height: 9px; border-radius: 2px;
  margin-right: .4rem; }}
section[data-testid="stSidebar"] .gx-note b {{ display: block; }}
</style>
"""

BUCKET_COLOURS = {
    "Disclosed securities": P.BLUE, "Cash": "#6d7c92", "Derivatives": "#8b99ad",
    "Other assets": "#a9b4c4", "Undisclosed": P.NEUTRAL, "Rounding excess": P.MUTED,
}
ICONS = {Severity.ERROR: "✕", Severity.WARNING: "▲", Severity.INFO: "ℹ"}


def pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


def inject() -> None:
    st.html(CSS)


def header(title: str, subtitle: str) -> None:
    st.html(f'<div class="gx-head"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>')


def section(title: str, subtitle: str = "") -> None:
    sub = f'<div class="gx-sub">{escape(subtitle)}</div>' if subtitle else ""
    st.html(f'<div class="gx-title">{escape(title)}</div>{sub}')


def cards(items: list[tuple[str, str, str]]) -> None:
    """Metric cards from (label, value, note) tuples."""
    body = "".join(
        f'<div class="gx-card"><div class="l">{escape(label)}</div>'
        f'<div class="v">{escape(value)}</div><div class="n">{escape(note)}</div></div>'
        for label, value, note in items)
    st.html(f'<div class="gx-grid">{body}</div>')


def note(title: str, text: str = "") -> None:
    st.html(f'<div class="gx-note"><b>{escape(title)}</b> <span>{escape(text)}</span></div>')


def issue_list(issues: list[Issue]) -> None:
    """Findings with an icon and a word, so severity never relies on colour."""
    for i in sorted(issues, key=lambda x: list(Severity).index(x.severity)):
        subject = f"{i.subject}: " if i.subject else ""
        note(f"{ICONS[i.severity]} {i.severity.value}", subject + i.message)


def composition_bar(parts: dict[str, float]) -> None:
    """One bar for the whole portfolio, split into what is and is not known."""
    shown = {k: v for k, v in parts.items() if v > 0}
    total = sum(shown.values()) or 1
    blocks, legend = "", ""
    for name, value in shown.items():
        share, colour = value / total, BUCKET_COLOURS[name]
        inside = share > 0.09
        text = f'<span style="padding-left:.6rem">{pct(value)}</span>' if inside else ""
        blocks += (f'<div title="{escape(name)}: {pct(value, 2)}" '
                   f'style="flex:{share:.6f} 1 0;background:{colour}">{text}</div>')
        legend += (f'<span><i style="background:{colour}"></i>{escape(name)}'
                   f'{"" if inside else " " + pct(value, 2)}</span>')
    label = ", ".join(f"{k} {pct(v, 2)}" for k, v in shown.items())
    st.html(f'<div class="gx-bar" role="img" aria-label="{escape(label)}">{blocks}</div>'
            f'<div class="gx-legend">{legend}</div>')
