"""
frontend/processing_page.py - Screen 3: Processing.
Shows the REAL steps of the engine as they run. No made-up percentages:
only real counts such as "7 of 12 finished".
"""
import streamlit as st

from backend.verification_engine import STEPS, verify_references
from config import settings

_ICON = {"pending": "⚪", "running": "⏳", "done": "✅", "skipped": "⏭️"}


def render():
    refs = st.session_state.get("refs")
    if not refs:
        st.session_state["stage"] = "input"
        st.rerun()
        return
    st.header("Checking your references")
    st.caption(f"{len(refs)} reference(s). This can take a little while because every DOI is checked "
               "with real services.")
    box = st.container()
    lines = {key: box.empty() for key, _ in STEPS}
    labels = dict(STEPS)
    state = {key: ("pending", "") for key, _ in STEPS}

    def paint(key):
        s, detail = state[key]
        lines[key].markdown(f"{_ICON[s]} **{labels[key]}**" + (f" – {detail}" if detail else ""))

    for key, _ in STEPS:
        paint(key)

    def progress(step, status, detail):
        # called from the main thread only (the engine never calls it from worker threads)
        state[step] = (status, detail)
        paint(step)

    try:
        batch = verify_references(refs, progress)
    except Exception as exc:     # last safety net - show a clear message instead of a crash
        st.error(f"Something unexpected went wrong: {type(exc).__name__}. Please try again.")
        st.button("Back", on_click=lambda: st.session_state.update(stage="input"))
        return
    st.session_state["batch"] = batch
    if st.session_state.get("save_history"):
        try:
            from database.database import HistoryDB
            HistoryDB().save_batch(batch.summary, batch.duration_seconds)
        except Exception:
            st.warning("The optional history could not be saved.")
    st.session_state["stage"] = "results"
    st.rerun()
