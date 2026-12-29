"""Session state. Uploaded data lives only in the browser session, never on disk."""

from __future__ import annotations

import streamlit as st

from core.data_loader import (
    load_demo_library, load_demo_portfolios, load_reference,
)
from core.matching import SecurityMaster, build_master
from core.models import Library
from core.portfolio import Analysis, analyse


def initialise() -> None:
    if "library" not in st.session_state:
        load_demo(next(iter(load_demo_portfolios())))


def load_demo(name: str) -> None:
    """Load the synthetic universe on its own, with no real instruments."""
    st.session_state.library = load_demo_library()
    st.session_state.mappings = []
    st.session_state.import_log = []
    set_portfolio(load_demo_portfolios()[name], name)
    library_changed()


def start_empty() -> None:
    """A clean workspace, with your private instrument list if you have one."""
    st.session_state.library = load_reference()
    st.session_state.mappings = []
    st.session_state.import_log = []
    set_portfolio({}, "My portfolio")
    library_changed()


def library() -> Library:
    return st.session_state.library


def library_changed() -> None:
    st.session_state.master = build_master(library(), st.session_state.mappings)


def master() -> SecurityMaster:
    return st.session_state.master


def set_portfolio(allocations: dict[str, float], name: str) -> None:
    st.session_state.allocations = allocations
    st.session_state.portfolio_name = name
    set_draft(allocations)
    reset_scenario()


def set_draft(allocations: dict[str, float]) -> None:
    """Draft allocations being edited in the builder; not analysed until applied."""
    st.session_state.draft = dict(allocations)
    st.session_state.draft_version = st.session_state.get("draft_version", 0) + 1


def reset_scenario(allocations: dict[str, float] | None = None) -> None:
    st.session_state.scenario = dict(allocations or st.session_state.allocations)
    st.session_state.scenario_version = st.session_state.get("scenario_version", 0) + 1


def analysis() -> Analysis | None:
    """The applied portfolio, or None when there is not one yet."""
    if not st.session_state.allocations:
        return None
    return analyse(st.session_state.allocations, library(), master())


def require_analysis() -> Analysis:
    current = analysis()
    if current is None:
        st.info("There is no portfolio yet. Set allocations in Portfolio Builder and apply them.")
        st.stop()
    return current


def uses_synthetic() -> bool:
    return any(library().get(i).synthetic for i in st.session_state.allocations)
