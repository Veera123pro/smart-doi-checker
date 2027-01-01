"""
app.py - the Streamlit entry point.   Run with:   streamlit run app.py

It only decides WHICH screen to show. All checking logic lives in backend/.
"""
import os

import streamlit as st

from config import settings

st.set_page_config(page_title=settings.APP_NAME, page_icon="🔎", layout="wide")

# Contact email for Crossref's polite pool: read from Streamlit secrets (never from code).
try:
    if "CONTACT_EMAIL" in st.secrets and not os.environ.get("DOI_CHECKER_CONTACT_EMAIL"):
        os.environ["DOI_CHECKER_CONTACT_EMAIL"] = str(st.secrets["CONTACT_EMAIL"])
except Exception:
    pass  # no secrets file: that is fine

from frontend import (about_page, find_references_page, home, input_page, processing_page,  # noqa: E402
                      reference_details, results_page, theme)

PAGES = ["Home", "Check References", "Find References", "About"]

st.session_state.setdefault("page", "Home")
st.session_state.setdefault("stage", "input")
st.session_state.setdefault("ref_text", "")
st.session_state.setdefault("dark_mode", False)
st.session_state.setdefault("save_history", False)

with st.sidebar:
    st.markdown(f"### 🔎 {settings.APP_NAME}")
    st.radio("Navigation", PAGES, key="page", label_visibility="collapsed")
    st.toggle("Dark theme", key="dark_mode")
    with st.expander("Connection test"):
        st.caption("Checks that this computer can reach Crossref, DataCite and doi.org "
                   "(one quick request each, using a public test DOI – none of your references are sent).")
        if st.button("Run connection test"):
            from backend.diagnostics import run_connectivity_check
            with st.spinner("Testing…"):
                for row in run_connectivity_check():
                    icon = "✅" if row["ok"] else "❌"
                    st.markdown(f"{icon} **{row['service']}** – {row['seconds']:.1f} s")
                    st.caption(row["message"])
            if not settings.contact_email():
                st.caption("Tip: set DOI_CHECKER_CONTACT_EMAIL (see README) for Crossref's faster polite pool.")
    with st.expander("History (optional)"):
        st.checkbox("Save a counts-only summary of each check on this server", key="save_history",
                    help="Stores only the date and the number of references per status. "
                         "No reference text and no DOIs.")
        try:
            from database.database import HistoryDB
            db = HistoryDB()
            rows = db.list_batches(5)
            for r in rows:
                st.caption(f"{r['created_at'][:16]} · {r['total']} refs")
            if rows and st.button("Delete history"):
                db.clear()
                st.rerun()
        except Exception:
            st.caption("History is not available here.")

theme.apply_theme("dark" if st.session_state["dark_mode"] else "light")

page = st.session_state["page"]
if page == "Home":
    home.render()
elif page == "Find References":
    find_references_page.render()
elif page == "About":
    about_page.render()
else:
    stage = st.session_state["stage"]
    if stage == "processing":
        processing_page.render()
    elif stage == "results":
        results_page.render()
    elif stage == "details":
        reference_details.render()
    else:
        input_page.render()
