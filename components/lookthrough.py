"""Page 3: trace any exposure back to the instruments that create it."""

import streamlit as st

from components import exposure_charts as charts
from components import state
from components.holdings_table import download, export_percent, exposure_table, percent_table
from components.theme import cards, header, pct, section
from core.models import Bucket


def render() -> None:
    header("Look-through analysis",
           "Trace each underlying exposure back to the instruments that create it.")
    a = state.require_analysis()
    e = a.result.exposures
    if e.empty:
        st.info("No underlying securities are known. Upload holdings in Portfolio Builder.")
        return
    contributions = a.result.contributions
    securities = contributions[contributions["bucket"] == Bucket.SECURITY]

    section("How much am I exposed to one company?")
    key = st.selectbox(
        "Security", list(e.index), key="lt_security",
        format_func=lambda k: f"{e.at[k, 'security_name']} ({e.at[k, 'ticker'] or 'no ticker'})")
    row = e.loc[key]
    cards([
        ("Total exposure", pct(row["total"], 2), row["isin"] or "No identifier available"),
        ("Held directly", pct(row["direct"], 2), "Your own position"),
        ("Held through ETFs", pct(row["indirect"], 2), "Allocation × weight inside each ETF"),
        ("Rank", f"{e.index.get_loc(key) + 1} of {len(e)}", "By total exposure"),
    ])
    trace = securities[securities["key"] == key].sort_values("exposure", ascending=False)
    trace = trace[["instrument_name", "allocation", "weight", "exposure", "method"]].rename(
        columns={"instrument_name": "Instrument", "allocation": "Portfolio allocation",
                 "weight": "Weight inside instrument", "exposure": "Exposure",
                 "method": "Matched by"})
    percent_table(trace, ["Portfolio allocation", "Weight inside instrument", "Exposure"],
                  "lt_trace")

    section("Exposure by instrument and company",
            "Each cell is allocation × weight. The 12 largest securities are shown.")
    top = list(e.head(12).index)
    grid = securities[securities["key"].isin(top)].pivot_table(
        index="instrument_name", columns="key", values="exposure", aggfunc="sum")[top]
    charts.show(charts.heatmap(
        grid.set_axis([e.at[k, "security_name"] for k in top], axis=1)), "lt_heat")

    section("All underlying securities")
    table = exposure_table(e)
    percent = ["Direct", "Indirect", "Total"]
    percent_table(table, percent, "lt_all", bars="Total")
    left, right = st.columns(2)
    with left:
        download("Download exposures (CSV)", export_percent(table, percent),
                 "gulfxray_exposures.csv", "lt_dl1")
    with right:
        audit = contributions.drop(columns=["bucket"]).assign(
            bucket=[Bucket(b).value for b in contributions["bucket"]])
        download("Download calculation trail (CSV)",
                 export_percent(audit, ["allocation", "weight", "exposure"]),
                 "gulfxray_calculation_trail.csv", "lt_dl2")
