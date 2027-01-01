"""
backend/export_service.py
-------------------------
Builds the CSV and Excel downloads (in memory, so it also works on hosts
where the disk is temporary). Every row says which source each metadata
value came from. Candidate DOIs are labelled as suggestions, not facts.

Security: text that starts with = + - @ could be run as a formula by Excel,
so such cells get a leading apostrophe-like guard (a single quote).
"""
import io
from datetime import datetime
from urllib.parse import quote_plus

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

COLUMNS = [
    "Ref No", "Original Reference", "Extracted DOI", "Google Scholar Search URL (manual review)", "Google Scholar Review", "Status", "Explanation",
    "Flags", "Duplicate Of", "DOI Resolution (doi.org)", "Registration Agency",
    "Metadata Source (used for comparison)", "Retrieved Title", "Retrieved Authors",
    "Retrieved Year", "Retrieved Journal", "Volume", "Issue", "Pages",
    "Title Check", "Author Check", "Year Check", "Journal Check", "DOI Check",
    "Mismatch Details", "Registry Disagreement", "Crossref Result", "DataCite Result",
    "Errors", "Suggested Matches (not verified)",
    "arXiv Preprint Detected", "arXiv ID", "arXiv Record URL",
    "Retracted Reference", "Retraction Notice DOI", "Retraction Evidence",
]

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe(value):
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def _lookup_text(lk) -> str:
    if lk is None:
        return "not checked"
    if lk.outcome == "found":
        return "found"
    if lk.outcome == "not_found":
        return "not found"
    return f"error: {lk.error_code} {lk.error_message}".strip()


def _check_text(checks, field) -> str:
    return " | ".join(f"{c.source}: {c.outcome} – {c.detail}" for c in checks if c.field == field)


def result_to_row(r) -> dict:
    primary = None
    if r.primary_source == "Crossref" and r.crossref and r.crossref.outcome == "found":
        primary = r.crossref.metadata
    elif r.primary_source == "DataCite" and r.datacite and r.datacite.outcome == "found":
        primary = r.datacite.metadata
    checks = [c for lst in r.checks.values() for c in lst]
    mism = [f"{c.source} {c.field}: {c.detail}" for c in checks if c.outcome == "mismatch"]
    cands = [f"{c.doi} ({c.source}; title similarity {c.title_score:.0f}/100; "
             f"first author found: {c.first_author_found}; year match: {c.year_match}) {c.title}"
             for c in r.candidates]
    errs = [f"{e['code']} [{e['source']}]: {e['message']} {e['detail']}".strip()
            for e in (r.errors + r.search_errors)]
    row = {
        "Ref No": r.index,
        "Original Reference": r.original,
        "Extracted DOI": r.doi,
        # Google Scholar has no supported public search API. This URL opens a
        # user-driven search; it is NOT evidence that Scholar indexed the work.
        "Google Scholar Search URL (manual review)": "https://scholar.google.com/scholar?q=" + quote_plus(r.title_guess or r.text),
        "Google Scholar Review": "Manual confirmation required; search link is not proof of indexing",
        "Status": r.status,
        "Explanation": r.explanation,
        "Flags": "; ".join(r.flags),
        "Duplicate Of": r.duplicate_of if r.duplicate_of is not None else "",
        "DOI Resolution (doi.org)": r.resolver.outcome if r.resolver else "not checked",
        "Registration Agency": r.resolver.agency if r.resolver else "",
        "Metadata Source (used for comparison)": r.primary_source,
        "Retrieved Title": primary.title if primary else "",
        "Retrieved Authors": primary.authors_text() if primary else "",
        "Retrieved Year": primary.year if primary and primary.year else "",
        "Retrieved Journal": primary.container if primary else "",
        "Volume": primary.volume if primary else "",
        "Issue": primary.issue if primary else "",
        "Pages": primary.pages if primary else "",
        "Title Check": _check_text(checks, "Title"),
        "Author Check": _check_text(checks, "Authors"),
        "Year Check": _check_text(checks, "Year"),
        "Journal Check": _check_text(checks, "Journal"),
        "DOI Check": _check_text(checks, "DOI"),
        "Mismatch Details": " || ".join(mism),
        "Registry Disagreement": " ".join(n for n in r.registry_notes if "differ" in n),
        "Crossref Result": _lookup_text(r.crossref),
        "DataCite Result": _lookup_text(r.datacite),
        "Errors": " || ".join(errs),
        "Suggested Matches (not verified)": " || ".join(cands),
        "arXiv Preprint Detected": "YES - manual review" if getattr(r, "is_arxiv", False) else "No",
        "arXiv ID": getattr(r, "arxiv_id", ""),
        "arXiv Record URL": getattr(r, "arxiv_url", ""),
        "Retracted Reference": "YES - Crossref relationship" if getattr(r, "retracted", False) else "No",
        "Retraction Notice DOI": getattr(r, "retraction_doi", ""),
        "Retraction Evidence": getattr(r, "retraction_notice", ""),
    }
    return {k: _safe(v) for k, v in row.items()}


def build_dataframe(results: list) -> pd.DataFrame:
    return pd.DataFrame([result_to_row(r) for r in results], columns=COLUMNS)


def to_csv_bytes(results: list) -> bytes:
    """UTF-8 with BOM so Excel shows accents correctly."""
    return build_dataframe(results).to_csv(index=False).encode("utf-8-sig")


def to_excel_bytes(results: list, summary: dict = None) -> bytes:
    df = build_dataframe(results)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Results", index=False)
        ws = writer.sheets["Results"]
        header_fill = PatternFill("solid", fgColor="2F6FED")
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for i, col in enumerate(COLUMNS, start=1):
            width = 14 if col in ("Ref No", "Retrieved Year", "Volume", "Issue", "Pages", "Duplicate Of") else (
                60 if col in ("Original Reference", "Explanation", "Mismatch Details", "Errors",
                              "Suggested Matches (not verified)", "Retraction Evidence") else 28)
            ws.column_dimensions[get_column_letter(i)].width = width
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "C2"
        ws.auto_filter.ref = ws.dimensions

        info = [("Generated", datetime.now().strftime("%Y-%m-%d %H:%M")),
                ("Note", "Statuses and similarity scores are aids for review, not proof of authenticity."),
                ("Note", "Suggested matches are NOT verified. Please check them yourself.")]
        if summary:
            info += [(k, v) for k, v in summary.items()]
        pd.DataFrame(info, columns=["Item", "Value"]).to_excel(writer, sheet_name="Summary", index=False)
        ws2 = writer.sheets["Summary"]
        ws2.column_dimensions["A"].width = 38
        ws2.column_dimensions["B"].width = 90
        for cell in ws2[1]:
            cell.font = Font(bold=True)
    return buf.getvalue()


def save_to_folder(data: bytes, filename: str, folder: str = "exports") -> str:
    """Optional helper: write a file into the exports/ folder and return its path."""
    import os
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, filename)
    with open(path, "wb") as fh:
        fh.write(data)
    return path
