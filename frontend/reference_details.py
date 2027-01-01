"""frontend/reference_details.py - Screen 5: details of ONE reference."""
import pandas as pd
from urllib.parse import quote_plus

from backend.citation_formatter import STYLES, format_citation
import streamlit as st

from backend.error_reporter import STATUS_EXPLANATIONS
from frontend.theme import badge

_OUTCOME = {"match": "✅ match", "mismatch": "❌ mismatch", "unknown": "❔ could not compare"}


def _back():
    st.session_state["stage"] = "results"


def _metadata_table(meta):
    rows = [("Title", meta.title), ("Authors", meta.authors_text()), ("Year", meta.year or ""),
            ("Journal / container", meta.container), ("Volume", meta.volume), ("Issue", meta.issue),
            ("Pages", meta.pages), ("DOI", meta.doi), ("Publisher", meta.publisher), ("Type", meta.work_type)]
    df = pd.DataFrame([(k, str(v) if v else "—") for k, v in rows], columns=["Field", "Value"])
    st.dataframe(df, hide_index=True, use_container_width=True,
                 column_config={"Field": st.column_config.TextColumn(width="medium"),
                                "Value": st.column_config.TextColumn(width="large")})


def _lookup_block(title, lk):
    st.markdown(f"**{title}**")
    if lk is None:
        st.caption("Not checked.")
    elif lk.outcome == "found":
        st.success(f"Record found in {lk.source}.")
        _metadata_table(lk.metadata)
    elif lk.outcome == "not_found":
        st.info(f"{lk.source} has no record for this DOI. (This alone does not make the DOI invalid.)")
    else:
        st.error(f"{lk.source} could not be checked – {lk.error_code}: {lk.error_message}")


def render():
    batch = st.session_state.get("batch")
    idx = st.session_state.get("detail_index")
    result = next((r for r in (batch.results if batch else []) if r.index == idx), None)
    if result is None:
        st.session_state["stage"] = "results"
        st.rerun()
        return
    r = result
    st.button("← Back to results", on_click=_back)
    main_col, action_col = st.columns([3.2, 1.25], gap="large")
    with main_col:
        st.header(f"Reference {r.index}")
        st.markdown(f"**Final status:** {badge(r.status)}", unsafe_allow_html=True)
        st.write(r.explanation)
        if getattr(r, "retracted", False):
            st.error("🔴 RETRACTED REFERENCE")
            st.write(r.retraction_notice or "Crossref records a retraction relationship for this work.")
            if r.retraction_doi:
                retraction_url = r.retraction_doi if r.retraction_doi.startswith(("http://", "https://")) else "https://doi.org/" + r.retraction_doi
                st.link_button("Open retraction notice DOI", retraction_url)
            st.caption("This warning is based on Crossref relationship metadata. Verify the publisher's retraction notice.")
        if getattr(r, "is_arxiv", False):
            st.warning("🟠 arXiv PREPRINT DETECTED")
            st.write("This reference points to an arXiv preprint. It is not automatically invalid; check whether a peer-reviewed version exists.")
            if r.arxiv_url:
                st.link_button("Open arXiv record", r.arxiv_url)
        st.caption(STATUS_EXPLANATIONS.get(r.status, ""))
    with action_col:
        st.markdown("#### Recommended action")
        if r.status == "Valid and Matched":
            st.success("Registry fields agree. Confirm the exact paper on Google Scholar before citing.")
        elif r.status == "Unverifiable – Technical Failure":
            st.warning("Retry after checking your network. A technical failure does not mean the DOI is invalid.")
        elif r.status == "Missing DOI":
            st.info("Review the suggested title match, then confirm it on the publisher page before using a DOI.")
        elif r.status in ("Valid with Mismatch", "Partial Metadata", "Not Found", "Unresolved"):
            st.warning("Compare the full title, authors, year and journal with the publisher record. Do not use a suggested correction without checking it.")
        else:
            st.info("Review the detailed comparison below before using this reference.")
        if r.doi_normalized:
            st.link_button("Open DOI", f"https://doi.org/{r.doi_normalized}", use_container_width=True)
        if search_meta := (r.crossref.metadata if r.primary_source == "Crossref" and r.crossref and r.crossref.outcome == "found" else
                           r.datacite.metadata if r.primary_source == "DataCite" and r.datacite and r.datacite.outcome == "found" else None):
            action_title = search_meta.title or r.title_guess or r.text
        else:
            action_title = r.title_guess or r.text
        st.link_button("Search Google Scholar", "https://scholar.google.com/scholar?q=" + quote_plus(action_title), use_container_width=True)
        with st.expander("How to correct it"):
            st.markdown("1. Open the DOI or search the exact title in Google Scholar.\n2. Open the publisher's original paper page.\n3. Compare title, all authors, year, journal, volume and pages.\n4. Correct the reference from the publisher record; do not guess missing fields.")
    if r.status == "Duplicate":
        st.caption(f"Its own check result was: **{r.base_status}**")
    if r.flags:
        st.write("Flags: " + " · ".join(r.flags))

    st.subheader("Original reference")
    st.text(r.original)
    search_meta = (r.crossref.metadata if r.primary_source == "Crossref" and r.crossref and r.crossref.outcome == "found" else
                   r.datacite.metadata if r.primary_source == "DataCite" and r.datacite and r.datacite.outcome == "found" else None)
    scholar_query = ((search_meta.title if search_meta and search_meta.title else r.title_guess) or r.text).strip()
    scholar_url = "https://scholar.google.com/scholar?q=" + quote_plus(scholar_query)
    st.markdown(f"[Search this publication in Google Scholar]({scholar_url})")
    scholar_state = st.selectbox("Google Scholar manual confirmation", ["Not checked", "Exact paper found", "No exact paper found"],
                                 key=f"scholar_review_detail_{r.index}")
    if scholar_state == "Exact paper found":
        st.success("You confirmed the exact publication appears in Google Scholar.")
    elif scholar_state == "No exact paper found":
        st.warning("No exact publication was found in your manual Scholar check. Review the reference carefully. This does not by itself prove the DOI is invalid.")
    st.caption("Manual confirmation only: open the exact paper, select Cite, and compare the citation details. Google Scholar does not provide a supported public search API for automatic confirmation. This checks whether a publication record can be identified; it does not detect plagiarism or prove that the research is original.")
    st.subheader("Extracted DOI")
    st.code(r.doi or "(no DOI found)", language=None)
    if r.other_dois:
        st.caption("Other DOI-like strings found (not checked): " + ", ".join(r.other_dois))

    if r.doi_normalized:
        st.subheader("DOI resolution (doi.org)")
        rs = r.resolver
        if rs is None:
            st.caption("Not checked.")
        else:
            msg = {"registered": "✅ The DOI is registered and has a web address.",
                   "not_registered": "❌ doi.org does not know this DOI.",
                   "no_url": "⚠️ The DOI is registered but has no web address.",
                   "error": f"⚠️ The doi.org check failed technically ({rs.error_code}). This is not proof that the DOI is wrong."
                   }.get(rs.outcome, rs.outcome)
            st.write(msg)
            if rs.agency:
                st.caption(f"Registration agency: {rs.agency}")
            if rs.target_url:
                st.caption(f"Points to: {rs.target_url}")

        st.subheader("Registry metadata")
        c1, c2 = st.columns(2)
        with c1:
            _lookup_block("Crossref", r.crossref)
        with c2:
            _lookup_block("DataCite", r.datacite)
        if r.primary_source:
            st.caption(f"Comparison below uses: {r.primary_source}")
            meta_for_citation = (r.crossref.metadata if r.primary_source == "Crossref" and r.crossref and r.crossref.outcome == "found" else
                                 r.datacite.metadata if r.primary_source == "DataCite" and r.datacite and r.datacite.outcome == "found" else None)
            if meta_for_citation:
                style = st.selectbox("Citation format", STYLES,
                                     index=STYLES.index(st.session_state.get("citation_style", "APA")),
                                     key=f"detail_style_{r.index}")
                st.caption("Registry-based citation. Resolve any mismatch shown below before copying it into your paper.")
                st.code(format_citation(meta_for_citation, style, r.index), language=None)
        for note in r.registry_notes:
            st.warning(note)

        if r.checks:
            st.subheader("Comparison with your reference")
            st.caption("Scores are hints, not proof. How they are calculated is explained on the About page.")
            rows = []
            for source, checks in r.checks.items():
                for c in checks:
                    rows.append({"Source": source, "Field": c.field, "Result": _OUTCOME[c.outcome],
                                 "Retrieved value": c.retrieved_value or "—", "Explanation": c.detail})
            st.dataframe(pd.DataFrame(rows).drop(columns=["Explanation"]), hide_index=True,
                         use_container_width=True)
            st.markdown("**Why each result was given**")
            for row in rows:
                st.markdown(f"- **{row['Source']} · {row['Field']}** ({row['Result']}) – {row['Explanation']}")
            for source, checks in r.checks.items():
                for c in checks:
                    if c.field == "Authors" and c.items:
                        st.markdown(f"**Author-by-author check ({source})**")
                        st.dataframe(pd.DataFrame([{"Registry author": i["name"], "Type": i["kind"],
                                                    "In your reference": i["status"], "Note": i["note"] or "—"}
                                                   for i in c.items]),
                                     hide_index=True, use_container_width=True)
            if r.title_guess:
                st.caption(f"Best guess of the title inside your reference: “{r.title_guess}”")

    if r.candidates:
        st.subheader("Possible matches (suggestions – NOT verified)")
        st.warning("These records only look similar to your reference. Nothing was assigned automatically. "
                   "Open each one and decide yourself.")
        rows = [{"Confidence": c.confidence, "Match score / 100": c.match_score,
                 "Source": c.source, "DOI": c.doi, "Title": c.title or "—", "Authors": c.authors or "—",
                 "Year": c.year or "—", "Journal": c.container or "—",
                 "Title similarity / 100": c.title_score,
                 "First author found": {True: "Yes", False: "No", None: "Unknown"}[c.first_author_found],
                 "Year matches": {True: "Yes", False: "No", None: "Unknown"}[c.year_match],
                 "DOI link": f"https://doi.org/{c.doi}",
                 "Scholar search": "https://scholar.google.com/scholar?q=" + quote_plus(c.title or "")}
                for c in r.candidates]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                     column_config={"DOI link": st.column_config.LinkColumn("Open DOI"),
                                    "Scholar search": st.column_config.LinkColumn("Search Scholar")})
        st.info("A suggested DOI is not automatically added to your reference. Open the DOI and Scholar result, then compare the complete title, author list, year and journal before accepting it.")

    errors = r.errors + r.search_errors
    st.subheader("Error details")
    if not errors:
        st.caption("No errors for this reference.")
    for e in errors:
        src = f" [{e['source']}]" if e["source"] else ""
        st.markdown(f"- **{e['code']}**{src}: {e['message']}" + (f" _{e['detail']}_" if e["detail"] else ""))
