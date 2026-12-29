"""Page 8: the methodology document, shown from the same file as the repository."""

import streamlit as st

import config
from components.theme import header


def render() -> None:
    header("Methodology", "How every number in the application is calculated.")
    text = (config.DOCS_DIR / "methodology.md").read_text(encoding="utf-8")
    st.markdown(text.split("\n", 1)[1])
    with st.expander("Data sources and permissions"):
        sources = (config.DOCS_DIR / "data_sources.md").read_text(encoding="utf-8")
        st.markdown(sources.split("\n", 1)[1])
