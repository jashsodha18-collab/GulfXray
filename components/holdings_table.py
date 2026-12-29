"""Tables, CSV downloads and the shared allocation editor."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import config
from core.data_loader import to_safe_csv
from core.models import Library


def percent_table(df: pd.DataFrame, percent: list[str], key: str, bars: str = "") -> None:
    """Show decimals as percentages; `bars` names one column drawn as an in-cell bar."""
    shown = df.copy()
    shown[percent] = shown[percent].astype(float) * 100
    formats = {c: st.column_config.NumberColumn(format="%.2f%%") for c in percent}
    if bars and len(shown):
        formats[bars] = st.column_config.ProgressColumn(
            format="%.2f%%", min_value=0, max_value=max(float(shown[bars].max()), 0.01))
    st.dataframe(shown, hide_index=True, width="stretch", column_config=formats, key=key)


def download(label: str, df: pd.DataFrame, filename: str, key: str) -> None:
    st.download_button(label, to_safe_csv(df), filename, "text/csv", key=key,
                       icon=":material/download:")


def exposure_table(exposures: pd.DataFrame) -> pd.DataFrame:
    """Reader-friendly ranking of every security, with decimal weights."""
    e = exposures.reset_index()
    return pd.DataFrame({
        "Rank": range(1, len(e) + 1), "Security": e["security_name"], "Identifier": e["isin"],
        "Ticker": e["ticker"], "Exchange": e["exchange"].replace("", config.NOT_DISCLOSED),
        "Sector": e["sector"].replace("", config.NOT_DISCLOSED),
        "Country": e["country"].replace("", config.NOT_DISCLOSED),
        "Direct": e["direct"], "Indirect": e["indirect"], "Total": e["total"],
        "Held via": e["sources"],
    })


def export_percent(df: pd.DataFrame, percent: list[str]) -> pd.DataFrame:
    """Rename decimal columns to `<name> (%)` and scale them for export."""
    out = df.copy()
    out[percent] = (out[percent].astype(float) * 100).round(6)
    return out.rename(columns={c: f"{c} (%)" for c in percent})


def allocation_editor(library: Library, allocations: dict[str, float], key: str) -> dict[str, float]:
    """Editable list of every available instrument. Returns decimal allocations."""
    instruments = [*library.funds.values(), *library.securities.values()]
    table = pd.DataFrame({
        "id": [i.id for i in instruments],
        "Instrument": [i.name for i in instruments],
        "Type": ["ETF" if i.id in library.funds else "Security" for i in instruments],
        "Ticker": [i.ticker for i in instruments],
        "Listed on": [i.listing_exchange or config.NOT_DISCLOSED for i in instruments],
        "Allocation %": [round(allocations.get(i.id, 0.0) * 100, 6) for i in instruments],
    })
    table = table.sort_values("Allocation %", ascending=False, kind="stable", ignore_index=True)
    edited = st.data_editor(
        table, key=key, hide_index=True, width="stretch", height=min(38 + 35 * len(table), 500),
        disabled=["Instrument", "Type", "Ticker", "Listed on"],
        column_config={
            "id": None,
            "Allocation %": st.column_config.NumberColumn(
                min_value=0.0, max_value=100.0, step=0.01, format="%.2f", required=True),
        })
    return {
        row["id"]: float(row["Allocation %"]) / 100
        for _, row in edited.iterrows()
        if pd.notna(row["Allocation %"]) and row["Allocation %"] > 0
    }
