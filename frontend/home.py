"""frontend/home.py - Screen 1: Home page."""
import streamlit as st

from config import settings

FEATURES = [
    ("🔗", "DOI validation", "Checks the DOI format and asks doi.org whether the DOI is registered."),
    ("📚", "Crossref + DataCite", "Reads real metadata from both registries and always shows the source."),
    ("🧪", "Reference comparison", "Compares title, authors, year and journal, and explains every difference."),
    ("🔍", "Missing DOI finder", "Suggests possible matches for references without a DOI. Suggestions are never auto-assigned."),
    ("♊", "Duplicate detection", "Finds repeated DOIs and repeated or slightly reformatted references."),
    ("📥", "Excel and CSV export", "Download the complete results, including mismatch details and sources."),
]


def _go_check():
    st.session_state["page"] = "Check References"
    st.session_state["stage"] = "input"


def render():
    st.markdown(
        f"""
        <div class="doi-hero">
            <div class="doi-eyebrow">Academic Reference Verification · v{settings.APP_VERSION}</div>
            <div><span class="logo doi-logo">🔎</span></div>
            <h1>{settings.APP_NAME}</h1>
            <div class="tagline">{settings.APP_TAGLINE}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    _, mid, _ = st.columns([1.2, 1, 1.2])
    with mid:
        st.button("Start Checking", type="primary", use_container_width=True, on_click=_go_check)
    st.write("")
    st.subheader("What it does")
    cols = st.columns(3, gap="medium")
    for i, (icon, title, text) in enumerate(FEATURES):
        delay = f"{i * 0.06:.2f}s"
        with cols[i % 3]:
            st.markdown(
                f'<div class="doi-card" style="animation-delay:{delay};">'
                f'<div class="doi-icon-pill">{icon}</div>'
                f'<h4>{title}</h4><p>{text}</p></div>',
                unsafe_allow_html=True,
            )
            st.write("")
    st.caption("Results are aids for review, not proof. Always check important references yourself.")
