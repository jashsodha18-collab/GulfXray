"""Page 4: how concentrated the portfolio is, and along which dimension."""

import streamlit as st

from components import exposure_charts as charts
from components import state
from components.holdings_table import download, export_percent, percent_table
from components.theme import cards, header, note, pct, section
from core.concentration import DIMENSIONS, by_dimension, by_instrument_listing, top_n


def render() -> None:
    header("Concentration analysis",
           "How much of the portfolio rests on a few companies, sectors, exchanges or countries.")
    a = state.require_analysis()
    c = a.concentration
    hhi = f"{c.hhi_low:.4f}" if c.is_exact else f"{c.hhi_low:.4f} to {c.hhi_high:.4f}"
    effective = (f"{c.effective_low:.1f}" if c.is_exact
                 else f"{c.effective_low:.1f} to {c.effective_high:.1f}")
    cards([
        *((f"Top {n} securities", pct(top_n(a.result, n)), "Combined share of the portfolio")
          for n in (5, 10, 20)),
        ("HHI", hhi, "0 is fully spread, 1 is a single holding"),
        ("Effective holdings", effective, "Equal-sized holdings with the same HHI"),
    ])
    if not c.is_exact:
        note("Why a range?",
             f"{pct(a.result.undisclosed)} of the portfolio is undisclosed. The range runs from "
             "that part being spread very thinly to all of it sitting in your largest holding.")

    left, right = st.columns([3, 2], gap="large")
    with left:
        dimension = st.segmented_control(
            "Break down by", list(DIMENSIONS), default="Sector", key="cn_dim") or "Sector"
        table = by_dimension(a.result, dimension)
        section(f"Exposure by {dimension.lower()}",
                "Shares of the whole portfolio. Grey is not a known security.")
        charts.show(charts.group_bar(table), "cn_group")
    with right:
        section("Cumulative concentration", "Share held in the largest securities, added in order.")
        charts.show(charts.cumulative_curve(a.result.exposures["total"]), "cn_curve")

    shown = table.drop(columns="kind").rename(columns={
        "group": dimension, "direct": "Direct", "indirect": "Indirect", "total": "Total"})
    percent = ["Direct", "Indirect", "Total"]
    percent_table(shown, percent, "cn_table", bars="Total")
    download(f"Download {dimension.lower()} breakdown (CSV)", export_percent(shown, percent),
             f"gulfxray_{dimension.lower().replace(' ', '_')}.csv", "cn_dl")

    if dimension == "Exchange":
        section("Where your instruments trade",
                "The exchange you deal on, before look-through. Compare with the chart above.")
        listing = by_instrument_listing(a.allocations, state.library()).assign(kind="security")
        charts.show(charts.group_bar(listing), "cn_listing")

    with st.expander("What these metrics mean"):
        st.markdown(
            "- **Top N**: the combined share of your N largest known securities.\n"
            "- **HHI** (Herfindahl-Hirschman Index): the sum of squared weights, using decimals. "
            "Two equal holdings give 0.50; one hundred give 0.01.\n"
            "- **Effective holdings**: 1 ÷ HHI. Thirty holdings dominated by two names can behave "
            "like five.\n"
            "- **Cash, derivatives and undisclosed weight** are never counted as securities, and "
            "known weights are never scaled up to hide them.")
