"""Page 7: where the data came from, what is missing, and manual mappings."""

import pandas as pd
import streamlit as st

import config
from components import state
from components.holdings_table import download, export_percent, percent_table
from components.theme import cards, composition_bar, header, issue_list, pct, section
from core.concentration import composition
from core.matching import ManualMapping, check_mapping
from core.models import Bucket
from core.validation import check_date_consistency, check_fund


def _fund_table(funds: list) -> pd.DataFrame:
    return pd.DataFrame([{
        "ETF": f.name, "Status": f.status,
        "Classification": f.classification.value if f.classification else config.NOT_DISCLOSED,
        "Coverage": f.coverage, "Disclosure date": str(f.as_of or config.NOT_DISCLOSED),
        "Holdings": len(f.holdings), "Data source": f.source or config.NOT_DISCLOSED,
        "Listed on": f.listing_exchange or config.NOT_DISCLOSED,
        "Domicile": f.domicile or config.NOT_DISCLOSED,
        "Invests in": f.geography or config.NOT_DISCLOSED,
    } for f in funds])


def _mappings() -> None:
    master = state.master()
    lines = master.lines
    open_keys = lines[
        (lines["bucket"] == Bucket.SECURITY) & ~lines["key"].str.startswith(("ISIN:", "SAMPLE:"))
    ].drop_duplicates("key").set_index("key")
    targets = master.securities[master.securities.index.str.startswith("ISIN:")]
    if open_keys.empty:
        st.caption("Every loaded security is identified, so there is nothing to map.")
    else:
        with st.form("dq_map", clear_on_submit=True):
            source = st.selectbox(
                "Unresolved security", list(open_keys.index), key="dq_source",
                format_func=lambda k: f"{open_keys.at[k, 'security_name']} "
                                      f"({open_keys.at[k, 'method'].lower()})")
            target = st.selectbox(
                "Is the same security as", list(targets.index), key="dq_target",
                format_func=lambda k: f"{targets.at[k, 'security_name']} ({k[5:]})")
            reason = st.text_input("Reason (kept in the audit trail)", key="dq_reason")
            if st.form_submit_button("Add mapping"):
                mapping = ManualMapping(source, target[5:], reason.strip())
                problem = check_mapping(mapping)
                if problem:
                    st.warning(problem)
                else:
                    st.session_state.mappings.append(mapping)
                    state.library_changed()
                    st.rerun()
    if st.session_state.mappings:
        audit = pd.DataFrame([m.__dict__ for m in st.session_state.mappings])
        st.dataframe(audit, hide_index=True, width="stretch", key="dq_audit")
        left, right = st.columns(2)
        with left:
            download("Download mapping audit (CSV)", audit, "gulfxray_mappings.csv", "dq_dl_map")
        if right.button("Remove last mapping", key="dq_undo"):
            st.session_state.mappings.pop()
            state.library_changed()
            st.rerun()


def render() -> None:
    header("Data quality",
           "Where each holdings file came from, how complete it is and what could not be matched.")
    current = state.analysis()
    if current:
        r = current.result
        cards([
            ("Holdings coverage", pct(r.coverage), "Contents known, from any source"),
            ("Verified holdings", pct(r.verified),
             "Valid ISIN, held directly or in an official file"),
            ("Undisclosed", pct(r.undisclosed), "Never rescaled away"),
        ])
        composition_bar(composition(r))
    funds = list(state.library().funds.values())
    section("ETF holdings files", "Listing, domicile and investment region are separate facts.")
    if funds:
        table = _fund_table(funds)
        percent_table(table, ["Coverage"], "dq_funds")
        download("Download data-quality report (CSV)", export_percent(table, ["Coverage"]),
                 "gulfxray_data_quality.csv", "dq_dl")
    else:
        st.caption("No ETF holdings are loaded. Add a file in Portfolio Builder.")

    section("Findings")
    held = [f for f in funds if f.id in st.session_state.allocations]
    findings = [
        *state.master().issues, *(i for f in funds for i in check_fund(f)),
        *check_date_consistency(held), *st.session_state.import_log,
    ]
    findings = list(dict.fromkeys(findings))
    if findings:
        issue_list(findings)
    else:
        st.caption("No findings.")
    section("Manual mappings",
            "Resolve a security the matching rules would not merge. Two valid ISINs can never be "
            "merged.")
    _mappings()
