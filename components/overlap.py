"""Page 5: which ETFs hold the same companies."""

import pandas as pd
import streamlit as st

from components import exposure_charts as charts
from components import state
from components.holdings_table import download, export_percent, percent_table
from components.theme import cards, header, note, pct, section
from core.overlap import all_overlaps, overlap


def render() -> None:
    header("ETF overlap",
           "For each pair of ETFs, the weight they have in common: the sum of the smaller "
           "weight in every shared security.")
    funds = [f for f in state.library().funds.values() if f.has_holdings]
    held = [f for f in funds if f.id in st.session_state.allocations]
    if len(funds) < 2:
        st.info("Load holdings for at least two ETFs to compare them.")
        return
    names = {f.id: f.name for f in funds}
    chosen = st.multiselect(
        "ETFs to compare", list(names), default=[f.id for f in (held if len(held) > 1 else funds)],
        format_func=names.get, key="op_funds")
    if len(chosen) < 2:
        st.info("Choose at least two ETFs.")
        return
    selected = [f for f in funds if f.id in chosen]
    pairs = all_overlaps(selected, state.master())

    if len(selected) > 2:
        section("Overlap matrix", "Percentage points in common. Open a pair below for warnings.")
        matrix = pd.DataFrame(index=names.values(), columns=names.values(), dtype=float)
        for p in pairs:
            matrix.at[p.fund_a.name, p.fund_b.name] = p.value
            matrix.at[p.fund_b.name, p.fund_a.name] = p.value
        order = [f.name for f in selected]
        charts.show(charts.heatmap(matrix.loc[order, order], "in common"), "op_matrix")

    pair = pairs[0]
    if len(pairs) > 1:
        ranked = sorted(pairs, key=lambda p: -p.value)
        index = st.selectbox(
            "Pair", range(len(ranked)), key="op_pair",
            format_func=lambda i: f"{ranked[i].fund_a.name} and {ranked[i].fund_b.name}")
        pair = ranked[index]
    pair = overlap(pair.fund_a, pair.fund_b, state.master())
    a, b = pair.fund_a, pair.fund_b
    cards([
        (pair.label, f"{pair.value * 100:.1f} pp", "Sum of the smaller weight in each security"),
        ("Shared securities", str(len(pair.shared)), "Matched by exact identifiers"),
        (f"{a.name}: weight in shared", pct(pair.shared_weight_a), f"As of {a.as_of}"),
        (f"{b.name}: weight in shared", pct(pair.shared_weight_b), f"As of {b.as_of}"),
    ])
    for text in pair.warnings:
        note("▲ Warning", text)
    if pair.shared.empty:
        st.info("No shared securities were found in the disclosed holdings.")
        return
    section("Shared securities")
    a_label, b_label = f"{a.ticker or a.name} weight", f"{b.ticker or b.name} weight"
    if a_label == b_label:
        a_label, b_label = f"{a_label} (A)", f"{b_label} (B)"
    table = pair.shared.reset_index(drop=True).set_axis(
        ["Security", "Identifier", a_label, b_label, "Contribution"], axis=1)
    percent = [a_label, b_label, "Contribution"]
    percent_table(table, percent, "op_table", bars="Contribution")
    download("Download shared securities (CSV)", export_percent(table, percent),
             "gulfxray_overlap.csv", "op_dl")
