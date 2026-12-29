"""Plotly charts. One house style; names are escaped because Plotly renders HTML."""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import Palette as P

BAR_PX = 30


def _short(name: str, limit: int = 30) -> str:
    return escape(name if len(name) <= limit else name[: limit - 1] + "…")


def _style(fig: go.Figure, height: int, legend: bool = False) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=0, r=44, t=44 if legend else 8, b=36),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", size=13, color=P.INK),
        showlegend=legend, bargap=0.42, barcornerradius=4,
        legend=dict(orientation="h", y=1.01, yanchor="bottom", x=0, title=None,
                    font=dict(color=P.MUTED), traceorder="normal"),
        hoverlabel=dict(bgcolor=P.SURFACE, bordercolor=P.AXIS, font=dict(color=P.INK)),
    )
    fig.update_xaxes(gridcolor=P.GRID, zerolinecolor=P.AXIS, tickfont=dict(color=P.MUTED),
                     title_font=dict(color=P.MUTED), fixedrange=True, automargin=True)
    fig.update_yaxes(tickfont=dict(color=P.INK), fixedrange=True, automargin=True)
    return fig


def show(fig: go.Figure, key: str) -> None:
    st.plotly_chart(fig, width="stretch", key=key, theme=None,
                    config={"displayModeBar": False, "responsive": True})


def direct_indirect_bar(exposures: pd.DataFrame, limit: int = 10) -> go.Figure:
    """Largest exposures, split into what is owned directly and through funds."""
    top = exposures.head(limit).iloc[::-1]
    names = [_short(n) for n in top["security_name"]]
    fig = go.Figure()
    for column, label, colour in (
        ("direct", "Held directly", P.GOLD), ("indirect", "Held through ETFs", P.BLUE)
    ):
        fig.add_bar(
            y=list(top.index), x=top[column] * 100, name=label, orientation="h",
            marker=dict(color=colour, line=dict(color=P.PAGE, width=1)), customdata=names,
            hovertemplate="%{customdata}<br>" + label + ": %{x:.2f}%<extra></extra>")
    fig.add_scatter(
        y=list(top.index), x=top["total"] * 100, mode="text", showlegend=False,
        text=[f"  {v * 100:.1f}%" for v in top["total"]], textposition="middle right",
        textfont=dict(color=P.INK), hoverinfo="skip", cliponaxis=False)
    fig.update_layout(barmode="stack")
    _style(fig, 90 + BAR_PX * len(top), legend=True)
    fig.update_yaxes(tickmode="array", tickvals=list(top.index), ticktext=names)
    fig.update_xaxes(ticksuffix="%", rangemode="tozero")
    return fig


def group_bar(table: pd.DataFrame) -> go.Figure:
    """Exposure by group. Grey marks anything that is not a known security group."""
    rows = table.iloc[::-1]
    grey = [k == "other" or g == "Not disclosed" for k, g in zip(rows["kind"], rows["group"])]
    fig = go.Figure(go.Bar(
        x=rows["total"] * 100, y=[_short(g) for g in rows["group"]], orientation="h",
        marker=dict(color=[P.NEUTRAL if g else P.BLUE for g in grey]),
        text=[f"{v * 100:.1f}%" for v in rows["total"]], textposition="outside",
        textfont=dict(color=P.INK), cliponaxis=False,
        hovertemplate="%{y}: %{x:.2f}%<extra></extra>"))
    _style(fig, 50 + BAR_PX * len(rows))
    fig.update_xaxes(ticksuffix="%")
    return fig


def heatmap(values: pd.DataFrame, unit: str = "of portfolio") -> go.Figure:
    """Sequential single-hue heatmap; values are decimals and are printed in each cell."""
    z = values * 100
    fig = go.Figure(go.Heatmap(
        z=z.values, x=list(range(z.shape[1])), y=list(range(z.shape[0])),
        colorscale=P.SEQUENTIAL[:4], zmin=0, xgap=2, ygap=2, showscale=False,
        text=[[f"{v:.1f}%" if pd.notna(v) and v > 0 else "" for v in r] for r in z.values],
        texttemplate="%{text}", textfont=dict(color="#ffffff", size=12),
        customdata=[[f"{escape(str(r))}<br>{escape(str(c))}" for c in z.columns]
                    for r in z.index],
        hoverongaps=False,
        hovertemplate="%{customdata}<br>%{z:.2f}% " + unit + "<extra></extra>"))
    _style(fig, 130 + 36 * len(z))
    fig.update_xaxes(tickmode="array", tickvals=list(range(z.shape[1])), showgrid=False,
                     ticktext=[_short(str(c), 20) for c in z.columns], tickangle=-30,
                     zeroline=False)
    fig.update_yaxes(tickmode="array", tickvals=list(range(z.shape[0])), autorange="reversed",
                     ticktext=[_short(str(i)) for i in z.index], showgrid=False, zeroline=False)
    return fig


def cumulative_curve(totals: pd.Series, limit: int = 30) -> go.Figure:
    """Cumulative share of the portfolio held in the n largest securities."""
    running = totals.head(limit).cumsum() * 100
    ranks = list(range(1, len(running) + 1))
    fig = go.Figure(go.Scatter(
        x=ranks, y=running, mode="lines+markers", line=dict(color=P.BLUE, width=2),
        marker=dict(size=8, line=dict(color=P.PAGE, width=2)),
        fill="tozeroy", fillcolor="rgba(51,140,237,0.10)", cliponaxis=False,
        hovertemplate="Largest %{x}: %{y:.1f}%<extra></extra>"))
    _style(fig, 300)
    fig.update_xaxes(title_text="Number of largest securities", showgrid=False)
    fig.update_layout(margin_b=60)
    fig.update_yaxes(ticksuffix="%", range=[0, 105], gridcolor=P.GRID,
                     tickfont=dict(color=P.MUTED))
    return fig


def change_bar(changes: pd.Series, limit: int = 12) -> go.Figure:
    """Percentage-point changes. Direction is shown by side and sign, not good or bad."""
    rows = changes[changes.abs() > 5e-6].head(limit).iloc[::-1]
    fig = go.Figure(go.Bar(
        x=rows * 100, y=[_short(str(n)) for n in rows.index], orientation="h",
        marker=dict(color=[P.BLUE if v >= 0 else P.GOLD for v in rows]),
        text=[f"{v * 100:+.1f}" for v in rows], textposition="outside",
        textfont=dict(color=P.INK), cliponaxis=False,
        hovertemplate="%{y}: %{x:+.2f} pp<extra></extra>"))
    _style(fig, 80 + BAR_PX * max(len(rows), 1))
    span = float(rows.abs().max() * 100) * 1.6 if len(rows) else 1
    fig.update_xaxes(title_text="Change in percentage points", range=[-span, span])
    fig.update_layout(margin_b=60)
    return fig
