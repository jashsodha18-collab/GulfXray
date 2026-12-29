"""Page 6: compare the portfolio with a hypothetical one. Descriptive only."""

import streamlit as st

from components import exposure_charts as charts
from components import state
from components.holdings_table import (
    allocation_editor, download, export_percent, percent_table,
)
from components.theme import cards, header, issue_list, pct, section
from core.models import has_errors
from core.portfolio import analyse, compare, shift_allocation
from core.validation import check_allocations


def _controls() -> dict[str, float]:
    library = state.library()
    with st.expander("Change one position and scale the rest", expanded=True):
        options = [*library.funds, *library.securities]
        base = st.session_state.scenario
        options.sort(key=lambda i: -base.get(i, 0))
        left, middle, right = st.columns([3, 3, 1.4], vertical_alignment="bottom")
        chosen = left.selectbox(
            "Instrument", options, format_func=lambda i: library.get(i).name, key="sc_pick")
        weight = middle.slider(
            "New allocation (%)", 0.0, 100.0, round(base.get(chosen, 0.0) * 100, 1), 0.5,
            key=f"sc_weight_{chosen}_{st.session_state.scenario_version}")
        if right.button("Apply change", width="stretch", key="sc_shift"):
            try:
                state.reset_scenario(shift_allocation(base, chosen, weight / 100))
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))
        st.caption("The other positions keep their proportions to each other. Set 0 to remove one.")
    with st.expander("Edit every allocation"):
        edited = allocation_editor(
            library, st.session_state.scenario, f"sc_edit_{st.session_state.scenario_version}")
        st.caption(f"Total: {pct(sum(edited.values()), 2)}")
    if st.button("Reset to original portfolio", key="sc_reset"):
        state.reset_scenario()
        st.rerun()
    return edited


def render() -> None:
    header("Scenario simulator",
           "See how a hypothetical allocation would change your exposure. Nothing here is a "
           "recommendation, and your saved portfolio is not altered.")
    original = state.require_analysis()
    allocations = _controls()
    issues = check_allocations(allocations)
    if has_errors(issues):
        issue_list(issues)
        return
    hypothetical = analyse(allocations, state.library(), state.master())
    result = compare(original, hypothetical, state.master())
    m = result.metrics

    def moved(name: str) -> str:
        row = m.loc[name]
        return f"Was {pct(row['original'])} ({row['change'] * 100:+.1f} pp)"

    low, high = hypothetical.concentration, original.concentration
    cards([
        *((name, pct(m.at[name, "hypothetical"]), moved(name))
          for name in ("Largest security", "Top 10", "Largest sector", "Holdings coverage")),
        ("HHI (known securities)", f"{low.hhi_low:.4f}", f"Was {high.hhi_low:.4f}"),
    ])
    if not (result.securities["change"].abs() > 5e-6).any():
        st.info("The hypothetical portfolio matches the original. Change an allocation above.")
        return
    left, right = st.columns(2, gap="large")
    with left:
        section("Change by security", "Largest moves. Right is more exposure, left is less.")
        charts.show(charts.change_bar(
            result.securities.set_index("security_name")["change"]), "sc_sec")
    with right:
        for name, table in result.dimensions.items():
            section(f"Change by {name.lower()}")
            charts.show(charts.change_bar(table["change"], 8), f"sc_{name}")
    section("Original and hypothetical exposure")
    table = result.securities.reset_index(drop=True).set_axis(
        ["Security", "Original", "Hypothetical", "Change (pp)"], axis=1)
    percent = ["Original", "Hypothetical", "Change (pp)"]
    percent_table(table, percent, "sc_table")
    download("Download comparison (CSV)", export_percent(table, percent),
             "gulfxray_scenario.csv", "sc_dl")
