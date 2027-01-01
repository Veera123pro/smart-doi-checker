"""frontend/results_page.py - Screen 4: Results (summary, exports, paged list)."""
import math

import streamlit as st
from urllib.parse import quote_plus

from backend.citation_formatter import STYLES, format_citation

from backend import export_service
from backend.models import (
    ALL_STATUSES, STATUS_DUPLICATE, STATUS_MATCHED, STATUS_MISMATCH, STATUS_MISSING_DOI,
    STATUS_NOT_FOUND, STATUS_PARTIAL, STATUS_TECH_FAIL, STATUS_UNRESOLVED,
)
from frontend.theme import badge

PAGE_SIZES = [10, 20, 50]
COLS = [0.45, 4.0, 2.1, 1.9, 1.05, 1.15]


def _open_details(index: int):
    st.session_state["detail_index"] = index
    st.session_state["stage"] = "details"


def _new_check():
    st.session_state["stage"] = "input"


def _go(page: int):
    st.session_state["res_page"] = page


def _reset_page():
    st.session_state["res_page"] = 1


def _short(text: str, n: int = 110) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def render():
    batch = st.session_state.get("batch")
    if batch is None:
        st.session_state["stage"] = "input"
        st.rerun()
        return
    s = batch.summary
    st.header("Results")
    st.markdown("""
    <style>
    /* Colour-coded horizontal citation choices, scoped to Check References only. */
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] > div { flex-wrap: wrap; gap: 7px; }
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] label {
        border: 1px solid #d5dce7; border-radius: 9px; padding: 5px 11px;
        background: #f8fafc; margin: 0;
    }
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] label:nth-child(1) { background:#e8efff; border-color:#9bb7ff; }
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] label:nth-child(2) { background:#e6f7ed; border-color:#9bd9b2; }
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] label:nth-child(3) { background:#fff0e5; border-color:#ffc69e; }
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] label:nth-child(4) { background:#f2eaff; border-color:#c9adf5; }
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] label:nth-child(5) { background:#fff8d9; border-color:#ead77a; }
    [class*="st-key-citation_style_reference_"] [data-testid="stRadio"] label:nth-child(6) { background:#e3f5f7; border-color:#9bd5dc; }
    </style>
    """, unsafe_allow_html=True)

    top = [("Total references", s["Total"]), ("Matched", s[STATUS_MATCHED]),
           ("Mismatched", s[STATUS_MISMATCH]), ("Missing DOI", s[STATUS_MISSING_DOI]),
           ("Duplicates", s[STATUS_DUPLICATE]), ("Not found", s[STATUS_NOT_FOUND]),
           ("Unverifiable", s[STATUS_TECH_FAIL])]
    cols = st.columns(len(top))
    for col, (label, value) in zip(cols, top):
        col.metric(label, value)
    extra = []
    if s[STATUS_PARTIAL]:
        extra.append(f"{s[STATUS_PARTIAL]} with partial metadata")
    if s[STATUS_UNRESOLVED]:
        extra.append(f"{s[STATUS_UNRESOLVED]} unresolved")
    st.caption((" · ".join(extra) + " · " if extra else "") + f"Checked in {batch.duration_seconds:.1f} seconds.")
    arxiv_count = sum(1 for r in batch.results if getattr(r, "is_arxiv", False))
    retracted_count = sum(1 for r in batch.results if getattr(r, "retracted", False))
    if arxiv_count or retracted_count:
        alert_cols = st.columns(2)
        if arxiv_count:
            alert_cols[0].warning(f"🟠 {arxiv_count} arXiv preprint reference(s) detected — review publication status.")
        if retracted_count:
            alert_cols[1].error(f"🔴 {retracted_count} retracted reference(s) detected — do not cite without resolving the warning.")
    selected_style = st.selectbox("Citation format", STYLES,
                                  index=STYLES.index(st.session_state.get("citation_style", "APA")),
                                  key="citation_style_results")
    st.session_state["citation_style"] = selected_style
    st.caption("Google Scholar checking is manual: open each search link, confirm the exact publication, and inspect its Cite menu. A search link is not proof of indexing.")

    if s[STATUS_TECH_FAIL]:
        st.warning("Some references could not be checked because of technical problems (timeouts, "
                   "rate limits or network errors). This does not mean their DOIs are wrong. "
                   "Open the details of such a reference to see the exact error, or use "
                   "“Connection test” in the sidebar.")

    d1, d2, d3 = st.columns([1, 1, 2])
    results = batch.results
    key = id(batch)                      # build the files once per result set, not on every click
    if st.session_state.get("_export_key") != key:
        st.session_state["_xlsx"] = export_service.to_excel_bytes(results, s)
        st.session_state["_csv"] = export_service.to_csv_bytes(results)
        st.session_state["_export_key"] = key
    d1.download_button("⬇ Excel (.xlsx)", st.session_state["_xlsx"], "doi_check_results.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       use_container_width=True)
    d2.download_button("⬇ CSV (.csv)", st.session_state["_csv"], "doi_check_results.csv",
                       mime="text/csv", use_container_width=True)
    d3.button("Check new references", on_click=_new_check)

    f1, f2 = st.columns([3, 1])
    present = [x for x in ALL_STATUSES if s[x]]
    chosen = f1.multiselect("Filter by status", present, default=[], placeholder="Show all",
                            on_change=_reset_page)
    size = f2.selectbox("Per page", PAGE_SIZES, index=0, on_change=_reset_page)
    shown = [r for r in results if not chosen or r.status in chosen]

    pages = max(1, math.ceil(len(shown) / size))
    page = min(max(1, st.session_state.get("res_page", 1)), pages)
    st.session_state["res_page"] = page
    start = (page - 1) * size
    visible = shown[start:start + size]

    st.markdown("---")
    h = st.columns(COLS)
    for c, t in zip(h, ["No.", "Reference", "DOI", "Status", "", ""]):
        c.markdown(f"**{t}**")
    for r in visible:
        c = st.columns(COLS)
        c[0].write(r.index)
        c[1].text(_short(r.original))
        if len(r.original) > 110:
            c[1].caption("Preview shortened for display; the complete pasted reference is retained and checked.")
        c[2].text(r.doi or "–")
        is_doi_mismatch = (r.base_status or r.status) == STATUS_MISMATCH
        display_status = "Invalid DOI for this reference" if is_doi_mismatch else r.status
        c[3].markdown(badge(display_status), unsafe_allow_html=True)
        if getattr(r, "retracted", False):
            c[3].error("🔴 RETRACTED")
        if getattr(r, "is_arxiv", False):
            c[3].warning("🟠 arXiv preprint")
        explain_key = f"show_explanation_{r.index}"
        st.session_state.setdefault(explain_key, False)
        if c[4].button("Explanation", key=f"explain_toggle_{r.index}", use_container_width=True):
            st.session_state[explain_key] = not st.session_state[explain_key]
        c[5].button("View Details", key=f"view_{r.index}", on_click=_open_details, args=(r.index,), use_container_width=True)

        # Per-reference citation style selector. Never format/link the WRONG DOI's
        # registry record as though it were the cited publication.
        registry_meta = None
        if r.primary_source == "Crossref" and r.crossref and r.crossref.outcome == "found":
            registry_meta = r.crossref.metadata
        elif r.primary_source == "DataCite" and r.datacite and r.datacite.outcome == "found":
            registry_meta = r.datacite.metadata

        suggested = next((candidate for candidate in r.candidates
                          if candidate.confidence == "High" and candidate.metadata
                          and candidate.metadata.doi and candidate.metadata.title), None)
        meta_for_style = suggested.metadata if is_doi_mismatch and suggested else (
            None if is_doi_mismatch else registry_meta)

        if is_doi_mismatch:
            st.error("Invalid DOI for this reference · The DOI resolves, but its registered paper does not match your citation. The supplied DOI link is disabled.")
        if meta_for_style:
            with st.container(border=True):
                heading = (f"Suggested corrected citation · Reference {r.index}"
                           if is_doi_mismatch else f"Citation format · Reference {r.index}")
                st.markdown(f"**{heading}**")
                style_key = f"citation_style_reference_{r.index}"
                if style_key not in st.session_state:
                    st.session_state[style_key] = st.session_state.get("citation_style", "APA")
                style = st.radio(
                    "Choose citation style", STYLES, key=style_key, horizontal=True,
                    label_visibility="collapsed",
                )
                st.code(format_citation(meta_for_style, style, r.index), language=None)
                link_cols = st.columns(2)
                if meta_for_style.doi:
                    doi_url = "https://doi.org/" + meta_for_style.doi
                    link_label = "Open suggested DOI / paper" if is_doi_mismatch else "Open DOI / paper"
                    link_cols[0].link_button(link_label, doi_url, use_container_width=True)
                else:
                    link_cols[0].caption("No DOI is available in the matching registry record.")
                title_for_scholar = (meta_for_style.title or r.title_guess or r.text).strip()
                scholar_url_for_style = "https://scholar.google.com/scholar?q=" + quote_plus(title_for_scholar)
                link_cols[1].link_button("Google Scholar", scholar_url_for_style, use_container_width=True)
                if is_doi_mismatch:
                    st.caption("Suggested from matching Crossref/DataCite metadata. Review the publisher page before replacing the DOI in your manuscript.")
        elif is_doi_mismatch:
            st.warning("No sufficiently reliable replacement DOI was found. Do not use the supplied DOI. Search the exact title in Google Scholar and confirm it on the publisher website.")
        else:
            st.caption(f"Citation formats will appear for reference {r.index} when usable registry metadata is available.")

        if st.session_state[explain_key]:
            with st.container(border=True):
                if getattr(r, "retracted", False):
                    st.error("🔴 RETRACTED REFERENCE — Crossref reports a retraction relationship. Check the retraction notice before citing.")
                    if r.retraction_doi:
                        st.markdown(f"[Open retraction notice DOI](https://doi.org/{r.retraction_doi})")
                if getattr(r, "is_arxiv", False):
                    st.warning("🟠 arXiv PREPRINT — this reference points to an arXiv record. Check whether a peer-reviewed version has since been published.")
                    if r.arxiv_url:
                        st.markdown(f"[Open arXiv record]({r.arxiv_url})")
                st.markdown(f"**Explanation – reference {r.index}**")
                st.write(r.explanation)
                st.caption("Full reference (original pasted text)")
                st.text(r.original)
                meta_for_search = None
                if r.primary_source == "Crossref" and r.crossref and r.crossref.outcome == "found":
                    meta_for_search = r.crossref.metadata
                elif r.primary_source == "DataCite" and r.datacite and r.datacite.outcome == "found":
                    meta_for_search = r.datacite.metadata
                # For a mismatched DOI, search the user's cited title, not the wrong DOI's title.
                scholar_query = ((r.title_guess if is_doi_mismatch else
                                  (meta_for_search.title if meta_for_search and meta_for_search.title else r.title_guess))
                                 or r.text).strip()
                scholar_url = "https://scholar.google.com/scholar?q=" + quote_plus(scholar_query)
                st.markdown(f"[Search this publication in Google Scholar]({scholar_url})")
                if (r.status == STATUS_MISSING_DOI or is_doi_mismatch) and r.candidates:
                    best = next((candidate for candidate in r.candidates
                                 if candidate.confidence == "High" and candidate.metadata
                                 and candidate.metadata.doi), None)
                    if best:
                        label = "Suggested correct DOI" if is_doi_mismatch else "Possible DOI suggestion"
                        st.markdown(f"**{label} (review before using)**")
                        st.write(f"High-confidence candidate · match score {best.match_score}/100 · {best.source}")
                        st.write(f"**Candidate title:** {best.title or '—'}")
                        st.link_button("Open suggested DOI", "https://doi.org/" + best.doi)
                        st.markdown(f"[Search candidate in Google Scholar](https://scholar.google.com/scholar?q={quote_plus(best.title or '')})")
                        st.caption("This DOI is suggested from registry metadata, not automatically substituted. Confirm the exact title, authors and year on the publisher page.")
                    else:
                        st.warning("No sufficiently reliable replacement DOI was found. Do not use the supplied DOI for this reference; verify the exact title with Google Scholar and the publisher.")
                elif r.status == STATUS_MISSING_DOI:
                    st.caption("No confident DOI candidate was returned. Try searching the exact title in Google Scholar and the publisher website.")
                meta = None
                if is_doi_mismatch:
                    meta = suggested.metadata if suggested else None
                elif r.primary_source == "Crossref" and r.crossref and r.crossref.outcome == "found":
                    meta = r.crossref.metadata
                elif r.primary_source == "DataCite" and r.datacite and r.datacite.outcome == "found":
                    meta = r.datacite.metadata
                if meta:
                    citation_source = suggested.source if is_doi_mismatch and suggested else r.primary_source
                    st.caption(f"{selected_style} citation generated from {citation_source} metadata — review any mismatches before using it.")
                    st.code(format_citation(meta, selected_style, r.index), language=None)
                    if meta.doi:
                        label = "Open suggested DOI" if is_doi_mismatch else "Open DOI"
                        st.markdown(f"[{label}: https://doi.org/{meta.doi}](https://doi.org/{meta.doi})")
                else:
                    st.info("No complete registry record is available, so a corrected citation is not generated. Check the publication manually.")
    if not shown:
        st.info("No references match this filter.")
        return

    p1, p2, p3 = st.columns([1, 2, 1])
    p1.button("← Previous", disabled=page <= 1, on_click=_go, args=(page - 1,), use_container_width=True)
    p2.markdown(f"<div style='text-align:center'>Page <b>{page}</b> of <b>{pages}</b> "
                f"· showing {start + 1}–{start + len(visible)} of {len(shown)}</div>", unsafe_allow_html=True)
    p3.button("Next →", disabled=page >= pages, on_click=_go, args=(page + 1,), use_container_width=True)
