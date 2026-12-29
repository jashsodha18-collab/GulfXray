"""Sidebar: brand, active portfolio and data status."""

import streamlit as st

import config
from components import state
from components.theme import note, pct


def brand() -> None:
    st.logo(config.ROOT / "assets" / "logo.svg", size="large")


def render() -> None:
    with st.sidebar:
        current = state.analysis()
        if current:
            note(st.session_state.portfolio_name,
                 f"{len(current.allocations)} instruments, "
                 f"{pct(current.result.coverage)} of contents known")
        if state.uses_synthetic():
            note("Synthetic data", "Every company, fund, code and weight in this portfolio is "
                 "invented.")
        st.caption(config.DISCLAIMER)
