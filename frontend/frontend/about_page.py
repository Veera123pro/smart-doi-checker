"""frontend/about_page.py - Screen 6: About."""
import streamlit as st

from backend.error_reporter import STATUS_EXPLANATIONS
from backend.models import ALL_STATUSES
from config import settings


def render():
    st.header("About Smart DOI Checker")
    st.caption(f"Version {settings.APP_VERSION}")

    st.subheader("What is a DOI?")
    st.write("A DOI (Digital Object Identifier) is a permanent code for a research paper, dataset or book, "
             "for example `10.1038/nature14539`. Writing `https://doi.org/` in front of it gives a link that "
             "should always lead to the item, even if the publisher moves it.")

    st.subheader("How the app works")
    st.markdown("""
1. **Split** your pasted text into separate references (your original text is never changed).
2. **Find the DOI** in each reference and check that it is written correctly.
3. **Ask Crossref and DataCite** for the real record of that DOI.
4. **Ask doi.org** whether the DOI is registered and which agency owns it.
5. **Compare** title, authors (and their order), year and journal with your reference.
6. **Find repeats** (same DOI, same text, or tiny formatting differences).
7. **Show a status** with a plain explanation. For references without a DOI, possible matches are *suggested*, never assigned.
""")

    st.subheader("Crossref and DataCite")
    st.write("Both are DOI registration agencies. **Crossref** mainly holds journal articles, books and "
             "conference papers. **DataCite** mainly holds datasets, software and other research outputs. "
             "A DOI belongs to one agency, so *not found in Crossref* does not mean *invalid*: it may simply "
             "be a DataCite (or other) DOI. If both agencies return data and disagree, the app shows both and "
             "does not silently pick one.")

    st.subheader("Status definitions")
    for s in ALL_STATUSES:
        st.markdown(f"- **{s}** – {STATUS_EXPLANATIONS[s]}")

    st.subheader("How similarity is calculated")
    st.markdown(f"""
Text is simplified first (no accents, lower case, no punctuation). Thresholds can be changed in `config/settings.py`.
- **Title:** how well the registry title appears *inside* your reference (0-100). Match at **{settings.TITLE_MATCH_THRESHOLD}** or more.
- **Authors:** family names of the first {settings.AUTHORS_TO_CHECK} registry authors must be found, in the same order. Initials are normalised (J. M. Smith, Smith JM, Smith, J.M.). With “et al.” only the first author is required. Organisations (corporate authors) are matched by their full name or acronym. Different initials are reported as a note, not a failure. Each author is listed separately on the details screen.
- **Year:** the year in your reference must equal the registry year.
- **Journal:** the name (or an abbreviation of its words) must appear in your reference.

These scores are **hints, not proof** that a reference is real or fake.
""")

    st.subheader("Limitations")
    st.markdown("""
- Free-text references come in many styles. Matching is best-effort and can be wrong in both directions.
- A one-year difference can be normal (online vs. print date).
- Some DOIs belong to other agencies (e.g. mEDRA, JaLC). The app can confirm they exist but may have no metadata to compare.
- Registries can be slow or temporarily unavailable. Then the status is *Unverifiable – Technical Failure*, never "invalid".
- The app is not 100% accurate. Please check important references yourself.
""")

    st.subheader("Privacy")
    st.markdown("""
- No login, no accounts, no payments.
- Your pasted text stays in your browser session and is **not saved** by this app.
- **DOIs** found in your references are sent to **Crossref**, **DataCite** and **doi.org** to look them up.
- For references **without a DOI**, the **reference text** is sent to Crossref and DataCite as a search query.
  Do not paste confidential or unpublished material.
- Optional history (off by default, local SQLite) stores **only counts per status** (no reference text, no DOIs). You can delete it at any time from the sidebar.
- Downloaded Excel/CSV files are created in memory for you and not stored on the server.
""")
