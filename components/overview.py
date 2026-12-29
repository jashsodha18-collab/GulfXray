"""Page 1: the answers most investors want first."""

import streamlit as st

from components import exposure_charts as charts
from components import state
from components.holdings_table import download, export_percent, exposure_table, percent_table
from components.theme import cards, composition_bar, header, pct, section
from core.concentration import by_dimension, composition


def render() -> None:
    header("Portfolio overview",
           "What you own once every ETF is opened up and combined with your direct positions.")
    a = state.require_analysis()
    r, e, c = a.result, a.result.exposures, a.concentration
    if len(e):
        top = e.iloc[0]
        largest = (pct(top["total"]),
                   f"{top['security_name']}: {pct(top['direct'])} direct, "
                   f"{pct(top['indirect'])} through ETFs")
    else:
        largest = ("None known", "No holdings are loaded for these instruments")
    effective = (f"{c.effective_low:.1f}" if c.is_exact
                 else f"{c.effective_low:.1f} to {c.effective_high:.1f}")
    cards([
        ("Largest underlying exposure", *largest),
        ("Direct / through ETFs", f"{pct(r.direct, 0)} / {pct(r.indirect, 0)}",
         "Known securities as a share of the portfolio"),
        ("Effective holdings", effective, f"{len(e)} known securities, weighted by size"),
        ("Holdings coverage", pct(r.coverage), f"{pct(r.undisclosed)} is undisclosed"),
        ("Verified holdings", pct(r.verified),
         "Valid ISIN, held directly or in an official file"),
    ])

    left, right = st.columns([3, 2], gap="large")
    with left:
        section("Largest underlying exposures", "Ten largest, as a share of the whole portfolio.")
        charts.show(charts.direct_indirect_bar(e), "ov_top")
    with right:
        section("Where the underlying companies are listed",
                "Not where your ETFs trade. Grey is not a listed security.")
        charts.show(charts.group_bar(by_dimension(r, "Exchange")), "ov_exchange")
        section("What the portfolio is made of")
        composition_bar(composition(r))

    repeated = e[e["sources"] > 1]
    section("Companies you hold more than once",
            f"{len(repeated)} securities reach you through more than one instrument and make up "
            f"{pct(repeated['total'].sum())} of the portfolio.")
    columns = ["Security", "Direct", "Indirect", "Total", "Held via"]
    if len(repeated):
        percent_table(exposure_table(repeated)[columns], ["Direct", "Indirect", "Total"],
                      "ov_repeat", bars="Total")
    download("Download all exposures (CSV)",
             export_percent(exposure_table(e), ["Direct", "Indirect", "Total"]),
             "gulfxray_exposures.csv", "ov_dl")
