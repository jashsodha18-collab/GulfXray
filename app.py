"""GulfXray entry point: `streamlit run app.py`."""

import streamlit as st

import config
from components import (
    concentration, data_quality, lookthrough, methodology, overlap, overview, portfolio_builder,
    scenario, sidebar, state, theme,
)

st.set_page_config(page_title=f"{config.APP_NAME} | {config.APP_TAGLINE}",
                   page_icon=":material/query_stats:", layout="wide")
theme.inject()
state.initialise()
sidebar.brand()

page = st.navigation([
    st.Page(overview.render, title="Portfolio Overview", icon=":material/dashboard:",
            url_path="overview", default=True),
    st.Page(portfolio_builder.render, title="Portfolio Builder", icon=":material/tune:",
            url_path="builder"),
    st.Page(lookthrough.render, title="Look-Through Analysis", icon=":material/search:",
            url_path="look-through"),
    st.Page(concentration.render, title="Concentration Analysis", icon=":material/bar_chart:",
            url_path="concentration"),
    st.Page(overlap.render, title="ETF Overlap", icon=":material/join_inner:",
            url_path="overlap"),
    st.Page(scenario.render, title="Scenario Simulator", icon=":material/compare_arrows:",
            url_path="scenario"),
    st.Page(data_quality.render, title="Data Quality", icon=":material/fact_check:",
            url_path="data-quality"),
    st.Page(methodology.render, title="Methodology", icon=":material/menu_book:",
            url_path="methodology"),
])
page.run()
sidebar.render()
