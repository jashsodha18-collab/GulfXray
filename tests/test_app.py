"""Renders every page headlessly and fails on any exception."""

import pytest
from streamlit.testing.v1 import AppTest

PAGES = ["overview", "portfolio_builder", "lookthrough", "concentration", "overlap", "scenario",
         "data_quality", "methodology"]


def render_page(module: str, empty: bool = False):
    import importlib

    import streamlit as st

    from components import state
    from core.models import Library

    state.initialise()
    if empty:
        state.start_empty()
        st.session_state.library = Library()  # ignore any private list on this machine
        state.library_changed()
    importlib.import_module(f"components.{module}").render()


def run(module, empty=False):
    return AppTest.from_function(render_page, args=(module, empty), default_timeout=30).run()


def test_app_starts():
    assert not AppTest.from_file("../app.py", default_timeout=30).run().exception


@pytest.mark.parametrize("module", PAGES)
def test_page_renders(module):
    assert not run(module).exception


@pytest.mark.parametrize("module", PAGES)
def test_page_renders_without_a_portfolio(module):
    assert not run(module, empty=True).exception


def test_scenario_shift_changes_the_hypothetical_portfolio():
    at = run("scenario")
    original = dict(at.session_state["allocations"])
    at.slider[0].set_value(60.0).run()
    at.button(key="sc_shift").click().run()
    assert not at.exception
    assert max(at.session_state["scenario"].values()) == pytest.approx(0.6)
    assert dict(at.session_state["allocations"]) == original


def test_loading_another_demo():
    at = run("portfolio_builder")
    at.selectbox(key="pb_demo").set_value("GCC blend").run()
    at.button(key="pb_load").click().run()
    assert not at.exception
    assert at.session_state["portfolio_name"] == "GCC blend"


@pytest.mark.parametrize("dimension", ["Exchange", "Country", "Asset class"])
def test_concentration_dimensions(dimension):
    at = run("concentration")
    at.button_group(key="cn_dim").set_value(dimension).run()
    assert not at.exception


def upload(at, key, name, content, submit):
    at.file_uploader(key=key).upload(name, content, "text/csv")
    next(b for b in at.button if b.label == submit).click()
    return at.run()


def test_upload_holdings_end_to_end():
    """An uploaded ETF replaces the empty entry and is looked through."""
    from core.models import Classification
    from tests.conftest import HOMES, BANK

    etf = "ZZTESTF00018"

    at = run("portfolio_builder")
    csv = (
        "fund_name,ticker,fund_isin,holdings_as_of_date,security_name,security_isin,weight_pct\n"
        f"Uploaded ETF,TST,{etf},2026-11-30,<b>Homes</b>,{HOMES},30\n"
        f"Uploaded ETF,TST,{etf},2026-11-30,Sample Bank,{BANK},8\n")
    at.selectbox(key="pb_kind").set_value(Classification.PARTIAL.value)
    at = upload(at, "pb_hfile", "holdings.csv", csv.encode(), "Import holdings")
    assert not at.exception
    fund = at.session_state["library"].funds[etf]
    assert fund.coverage == pytest.approx(0.38)
    assert not fund.is_complete


def test_upload_direct_positions_end_to_end():
    import config

    at = run("portfolio_builder")
    data = (config.DATA_DIR / "demo_direct_positions.csv").read_bytes()
    at = upload(at, "pb_dfile", "direct.csv", data, "Import positions")
    assert not at.exception
    assert sum(at.session_state["draft"].values()) == pytest.approx(1)
    at.button(key="pb_apply").click().run()
    assert len(at.session_state["allocations"]) == len(data.splitlines()) - 1


def test_html_in_file_text_is_escaped():
    from components.theme import escape

    assert escape("<img src=x onerror=1>") == "&lt;img src=x onerror=1&gt;"
