import io

import pandas as pd
from openpyxl import load_workbook

from backend.export_service import COLUMNS, build_dataframe, to_csv_bytes, to_excel_bytes
from backend.verification_engine import verify_batch
from tests import helpers as h
from tests.helpers import GOOD_REF

DOI = "10.1234/exp.1"


def _results(mock_http):
    h.full_ok(mock_http, DOI)
    h.search_endpoints(mock_http)
    text = GOOD_REF.format(doi=DOI) + "\n=cmd|' /C calc'!A0 Weird, A. (2001). Title about nothing in particular here. Journal."
    return verify_batch(text)


def test_csv_has_expected_columns_and_content(mock_http):
    out = _results(mock_http)
    df = pd.read_csv(io.BytesIO(to_csv_bytes(out.results)))
    assert list(df.columns) == COLUMNS
    assert len(df) == 2
    row = df.iloc[0]
    assert row["Status"] == "Valid and Matched" and row["Extracted DOI"] == DOI
    assert row["Metadata Source (used for comparison)"] == "Crossref"
    assert row["Retrieved Title"] == "Deep learning for reference checking"
    assert "Crossref: match" in row["Title Check"]


def test_excel_has_two_sheets_and_columns(mock_http):
    out = _results(mock_http)
    wb = load_workbook(io.BytesIO(to_excel_bytes(out.results, out.summary)))
    assert wb.sheetnames == ["Results", "Summary"]
    ws = wb["Results"]
    assert [c.value for c in ws[1]] == COLUMNS
    assert ws.max_row == 3
    assert ws.freeze_panes == "C2"


def test_formula_injection_is_neutralised(mock_http):
    out = _results(mock_http)
    df = build_dataframe(out.results)
    assert str(df.iloc[1]["Original Reference"]).startswith("'=")


def test_suggestions_labelled_unverified(mock_http):
    h.search_endpoints(mock_http, crossref_items=[{"DOI": "10.5/c", "title": ["T of paper"], "issued": {"date-parts": [[2020]]}}])
    out = verify_batch("Smith, J. (2020). Some text about a paper with no doi. Journal, 5.")
    df = build_dataframe(out.results)
    assert "10.5/c" in df.iloc[0]["Suggested Matches (not verified)"]
    assert df.iloc[0]["Extracted DOI"] == ""
