"""Find References: topic/year discovery, manual Scholar confirmation and citation export."""
from hashlib import sha1
from urllib.parse import quote_plus

import streamlit as st

from backend.citation_formatter import STYLES, format_citation
from backend.literature_search import doi_url, search_publications

DISPLAY_STYLES = ["IEEE", "Chicago", "Harvard", "APA", "Vancouver", "MLA"]


def _candidate_id(meta) -> str:
    identity = (meta.doi or meta.title or "unknown").casefold().strip()
    return sha1(identity.encode("utf-8")).hexdigest()[:14]


def _scholar_url(meta, query: str) -> str:
    exact_title = meta.title or query
    return "https://scholar.google.com/scholar?q=" + quote_plus(f'"{exact_title}"')


def _year_label(mode, start, end):
    if mode == "Before year": return f"Published before {start}"
    if mode == "After year": return f"Published after {start}"
    if mode == "Exact year": return f"Published in {start}"
    if mode == "Between years": return f"Published {start}–{end}"
    return "All publication years"


def render():
    st.markdown("<div class='find-hero'><div class='find-eyebrow'>RESEARCH DISCOVERY</div><h1>Find original research references</h1><p>Search scholarly registries, filter by publication year, then manually confirm the exact paper in Google Scholar.</p></div>", unsafe_allow_html=True)
    st.info("Crossref and DataCite help discover publications. Google Scholar confirmation is manual; this app does not scrape Scholar or claim automatic Scholar verification.")

    with st.container(border=True):
        query = st.text_input("Research title or topic", placeholder="e.g., machine learning for diabetes prediction", key="find_research_query")
        a, b, c = st.columns([1.15, 1, 1])
        year_mode = a.selectbox("Publication year", ["Any year", "Before year", "After year", "Between years", "Exact year"], key="find_year_mode")
        from datetime import date
        current_year = date.today().year
        year_from = None
        year_to = None
        if year_mode in ("Before year", "After year", "Exact year"):
            year_from = b.number_input("Year", min_value=1500, max_value=2200, value=2020, step=1, key="find_year_single")
            count = c.selectbox("Maximum results", [15, 20], index=1, key="find_count_simple")
        elif year_mode == "Between years":
            year_from = b.number_input("From year", min_value=1500, max_value=2200, value=2018, step=1, key="find_year_from")
            year_to = c.number_input("To year", min_value=1500, max_value=2200, value=current_year, step=1, key="find_year_to")
            count = st.selectbox("Maximum results", [15, 20], index=1, key="find_count_between")
        else:
            count = c.selectbox("Maximum results", [15, 20], index=1, key="find_count_any")
            b.caption("No year restriction")
        submitted = st.button("Search references", type="primary", use_container_width=True)

    if submitted:
        if len(query.strip()) < 3:
            st.warning("Please enter at least 3 characters.")
        elif year_mode == "Between years" and year_to < year_from:
            st.error("The end year must be greater than or equal to the start year.")
        else:
            with st.spinner("Searching Crossref and DataCite for complete publication records…"):
                result = search_publications(query, count, year_mode, year_from, year_to)
            st.session_state["literature_search_result"] = result
            st.session_state["literature_search_query"] = query.strip()
            st.session_state["literature_year_label"] = _year_label(year_mode, year_from, year_to)
            st.session_state["literature_verified_ids"] = set()

    result = st.session_state.get("literature_search_result")
    if not result:
        st.markdown("<div class='find-empty'><div class='find-empty-icon'>⌕</div><h3>Start with a research topic</h3><p>Choose a publication-year range to find relevant records with complete bibliographic metadata.</p></div>", unsafe_allow_html=True)
        return

    query_used = st.session_state.get("literature_search_query", result.get("query", ""))
    items = result.get("items", [])
    verified_ids = st.session_state.setdefault("literature_verified_ids", set())
    st.markdown(f"<div class='find-result-heading'><div><div class='find-eyebrow'>SEARCH RESULTS</div><h2>{len(items)} publications found</h2><p>{st.session_state.get('literature_year_label', 'All publication years')} · Crossref / DataCite</p></div></div>", unsafe_allow_html=True)
    if result.get("errors"):
        with st.expander("Search service notices", expanded=False):
            for error in result["errors"]: st.write(error)

    style = st.radio("Citation style", DISPLAY_STYLES, horizontal=True, index=DISPLAY_STYLES.index(st.session_state.get("literature_display_style", "APA")), key="literature_display_style")
    st.caption(f"All references below are displayed in {style}. Use the copy icon in each citation block to copy the complete reference.")

    if not items:
        st.warning("No complete records matched this search and year filter. Try a broader topic or different year range.")
        return

    for number, meta in enumerate(items, 1):
        cid = _candidate_id(meta)
        is_verified = cid in verified_ids
        with st.container(border=True):
            left, right = st.columns([5, 1.5])
            with left:
                st.markdown(f"**{number}. {meta.title}**")
                st.caption(f"{meta.authors_text(limit=7)} · {meta.year} · {meta.container or meta.publisher or 'Publication venue not supplied'} · {meta.source}")
            with right:
                if is_verified:
                    st.success("Scholar checked")
                else:
                    st.caption("Awaiting manual check")
            st.code(format_citation(meta, style, number), language=None)
            link1, link2, action = st.columns([1, 1, 1.6])
            if meta.doi:
                link1.link_button("Open DOI / paper", doi_url(meta.doi), use_container_width=True)
            else:
                link1.button("DOI unavailable", disabled=True, key=f"no_doi_{cid}", use_container_width=True)
            link2.link_button("Google Scholar", _scholar_url(meta, query_used), use_container_width=True)
            if is_verified:
                if action.button("Remove confirmation", key=f"unverify_{cid}", use_container_width=True):
                    verified_ids.discard(cid)
                    st.session_state["literature_verified_ids"] = verified_ids
                    st.rerun()
            else:
                if action.button("I checked this paper in Scholar", key=f"verify_{cid}", type="primary", use_container_width=True):
                    verified_ids.add(cid)
                    st.session_state["literature_verified_ids"] = verified_ids
                    st.rerun()
            st.caption("Before confirming: open the Scholar result, check its Cite menu, and compare the full title, authors and year with the publisher paper. The button records your manual review only.")

    verified = [m for m in items if _candidate_id(m) in verified_ids]
    st.divider()
    st.markdown(f"## Manually verified references ({len(verified)})")
    if not verified:
        st.caption("Your confirmed references will appear here. Only use this list after checking the exact Google Scholar record and publisher paper.")
        return
    verified_text = []
    for index, meta in enumerate(verified, 1):
        with st.container(border=True):
            st.markdown(f"**{index}. {meta.title}**")
            st.code(format_citation(meta, style, index), language=None)
            cols = st.columns([1, 1, 2])
            if meta.doi:
                cols[0].link_button("Open DOI", doi_url(meta.doi), use_container_width=True)
            else:
                cols[0].button("DOI unavailable", disabled=True, key=f"verified_no_doi_{index}", use_container_width=True)
            cols[1].link_button("Google Scholar", _scholar_url(meta, query_used), use_container_width=True)
        verified_text.append(format_citation(meta, style, index))
    st.download_button("Download verified references (.txt)", "\n\n".join(verified_text),
                       file_name=f"verified_references_{style.lower()}.txt", mime="text/plain",
                       type="primary", use_container_width=True)
