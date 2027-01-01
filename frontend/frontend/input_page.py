"""frontend/input_page.py - Screen 2: Reference input."""
import streamlit as st

from backend.input_processor import InputError, count_references, parse_input
from config import settings
from backend.citation_formatter import STYLES

PLACEHOLDER = (
    "Paste your references here - one per line, or separated by blank lines.\n\n"
    "Example:\n"
    "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521, 436-444. "
    "https://doi.org/10.1038/nature14539"
)


def _clear():
    st.session_state["ref_text"] = ""
    st.session_state.pop("input_error", None)


def _verify():
    text = st.session_state.get("ref_text", "")
    try:
        refs = parse_input(text)
    except InputError as exc:
        st.session_state["input_error"] = str(exc)
        return
    st.session_state.pop("input_error", None)
    st.session_state["refs"] = refs
    st.session_state["citation_style"] = st.session_state.get("citation_style_input", "APA")
    st.session_state["batch"] = None
    st.session_state["stage"] = "processing"


def render():
    st.header("Check References")
    st.write("Paste up to "
             f"{settings.MAX_REFERENCES} references. Each one is checked on its own.")
    st.text_area("References", key="ref_text", height=320, placeholder=PLACEHOLDER,
                 max_chars=settings.MAX_INPUT_CHARS, label_visibility="collapsed")
    st.selectbox("Citation format for corrected references", STYLES, index=STYLES.index("APA"),
                 key="citation_style_input", help="Choose the style required by your journal or conference.")
    n = count_references(st.session_state.get("ref_text", ""))
    over = n > settings.MAX_REFERENCES
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        counter = f"**{n}/{settings.MAX_REFERENCES}** references detected"
        st.markdown(f":red[{counter}]" if over else counter)
    with c2:
        st.button("Clear All", use_container_width=True, on_click=_clear)
    with c3:
        st.button("Verify References", type="primary", use_container_width=True, on_click=_verify)
    if over:
        st.error(f"Too many references: {n} detected, the limit is {settings.MAX_REFERENCES}.")
    if st.session_state.get("input_error"):
        st.error(st.session_state["input_error"])
    st.caption("Google Scholar is provided as a manual source-check link. The app does not scrape Scholar or claim a result is indexed automatically.")
    st.caption("Privacy: DOIs are sent to Crossref, DataCite and doi.org. For references WITHOUT a DOI, "
               "the reference text is sent to Crossref and DataCite as a search query. "
               "See the About page.")
