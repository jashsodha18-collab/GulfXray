"""Page 2: load data and set allocations."""

import streamlit as st

import config
from components import state
from components.holdings_table import allocation_editor
from components.theme import cards, header, issue_list, pct, section
from core.data_loader import (
    load_demo_portfolios, merge_funds, merge_securities, parse_direct, parse_holdings,
)
from core.models import Classification, Fund, Security, has_errors
from core.normalisation import (
    clean_ticker, is_valid_isin, normalise_exchange, normalise_isin,
)
from core.validation import check_allocations


def _template(label: str, filename: str) -> None:
    st.download_button(label, (config.DATA_DIR / filename).read_bytes(), filename, "text/csv",
                       key=f"tpl_{filename}", icon=":material/download:")


def _demo() -> None:
    left, right, blank = st.columns([3, 1.3, 1.6], vertical_alignment="bottom")
    name = left.selectbox("Synthetic demo portfolio", list(load_demo_portfolios()), key="pb_demo")
    if right.button("Load demo", width="stretch", key="pb_load"):
        state.load_demo(name)
        st.rerun()
    if blank.button("Start without demo data", width="stretch", key="pb_empty"):
        state.start_empty()
        st.rerun()
    st.caption("Either button replaces the current portfolio, uploads and mappings.")


def _upload_holdings() -> None:
    st.caption("Download the official holdings file yourself, arrange it to the template, then "
               "state honestly how complete it is. Files stay in this session only.")
    _template("Holdings template (CSV)", "holdings_template.csv")
    with st.form("pb_holdings", clear_on_submit=True):
        file = st.file_uploader("ETF holdings CSV", type="csv", key="pb_hfile")
        options = [c.value for c in Classification]
        kind = st.selectbox("Classification", options, index=None, key="pb_kind",
                            placeholder="Choose how complete this file is")
        source = st.text_input("Data source", key="pb_source",
                               placeholder="For example: fund provider holdings file")
        submitted = st.form_submit_button("Import holdings")
    if not submitted:
        return
    if not file or not kind:
        st.warning("Choose both a file and a classification.")
        return
    result = parse_holdings(file.getvalue(), Classification(kind), source.strip())
    merge_funds(state.library(), result.funds)
    st.session_state.import_log += result.issues
    state.library_changed()
    state.set_draft(st.session_state.draft)
    if result.funds:
        st.success(f"Imported {len(result.funds)} ETF(s). Set the allocation below.")
    issue_list(result.issues)


def _upload_direct() -> None:
    _template("Direct positions template (CSV)", "direct_positions_template.csv")
    with st.form("pb_direct", clear_on_submit=True):
        file = st.file_uploader("Direct positions CSV", type="csv", key="pb_dfile")
        keep = st.checkbox("Keep my current ETF allocations", key="pb_keep")
        submitted = st.form_submit_button("Import positions")
    if not submitted:
        return
    if not file:
        st.warning("Choose a file.")
        return
    result = parse_direct(file.getvalue())
    st.session_state.import_log += result.issues
    if not has_errors(result.issues):
        merge_securities(state.library(), result.securities)
        state.library_changed()
        funds = state.library().funds
        kept = {k: v for k, v in st.session_state.draft.items() if keep and k in funds}
        state.set_draft({**kept, **result.allocations})
        st.success(f"Imported {len(result.allocations)} positions. Review and apply them below.")
    issue_list(result.issues)


def _add_instrument() -> None:
    st.caption("An ETF added here has no holdings, so it counts as undisclosed until you upload "
               "them.")
    with st.form("pb_add", clear_on_submit=True):
        kind = st.radio("Type", ["Security", "ETF"], horizontal=True, key="pb_type")
        a, b = st.columns(2)
        name = a.text_input("Name", key="pb_name")
        isin = b.text_input("ISIN", key="pb_isin")
        ticker = a.text_input("Ticker", key="pb_ticker")
        exchange = b.text_input("Listing exchange", key="pb_exchange")
        sector = a.text_input("Sector (optional)", key="pb_sector")
        country = b.text_input("Country, or fund domicile (optional)", key="pb_country")
        submitted = st.form_submit_button("Add instrument")
    if not submitted:
        return
    isin = normalise_isin(isin)
    if not name.strip() or not is_valid_isin(isin):
        st.warning("Enter a name and a valid ISIN. The check digit is verified.")
    elif isin in state.library():
        st.warning("An instrument with this ISIN is already available.")
    else:
        common = {"name": name.strip(), "isin": isin, "ticker": clean_ticker(ticker)}
        venue = normalise_exchange(exchange)
        if kind == "ETF":
            merge_funds(state.library(), [Fund(
                **common, listing_exchange=venue, domicile=country.strip())])
        else:
            merge_securities(state.library(), [Security(
                **common, exchange=venue, sector=sector.strip(), country=country.strip())])
        state.library_changed()
        state.set_draft(st.session_state.draft)
        st.success("Added. Set its allocation below.")


def render() -> None:
    header("Portfolio builder",
           "Load holdings, add positions and set allocations. Between 2 and 20 instruments, "
           "totalling 100%.")
    tabs = st.tabs(["Demo portfolios", "Upload ETF holdings", "Upload direct positions",
                    "Add an instrument"])
    for tab, content in zip(tabs, (_demo, _upload_holdings, _upload_direct, _add_instrument)):
        with tab:
            content()

    section("Allocations", "Edit the last column. Use 0 to leave an instrument out.")
    draft = allocation_editor(
        state.library(), st.session_state.draft, f"pb_edit_{st.session_state.draft_version}")
    issues = check_allocations(draft)
    total = sum(draft.values())
    cards([
        ("Total allocated", pct(total, 2), "Must be 100%"),
        ("Remaining", f"{(1 - total) * 100:+.2f} pp", "Left to allocate"),
        ("Instruments", str(len(draft)),
         f"{config.MIN_INSTRUMENTS} to {config.MAX_INSTRUMENTS} allowed"),
    ])
    issue_list(issues)
    left, right = st.columns([2, 1.2], vertical_alignment="bottom")
    name = left.text_input("Portfolio name", st.session_state.portfolio_name, max_chars=60,
                           key=f"pb_pname_{st.session_state.draft_version}")
    if right.button("Apply portfolio", type="primary", width="stretch", key="pb_apply",
                    disabled=has_errors(issues)):
        state.set_portfolio(draft, name.strip() or "My portfolio")
        st.rerun()
    if draft != st.session_state.allocations and not has_errors(issues):
        st.caption("You have changes that are not applied yet.")
