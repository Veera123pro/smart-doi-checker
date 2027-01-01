"""UI smoke tests using Streamlit's AppTest (no browser needed), with mocked APIs."""
import os

from streamlit.testing.v1 import AppTest

from tests import helpers as h
from tests.helpers import GOOD_REF

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")
DOI = "10.1234/ui.1"


def _app():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_home_page_renders_with_navigation_and_theme_toggle():
    at = _app()
    assert at.radio[0].options == ["Home", "Check References", "Find References", "About"]
    assert at.toggle[0].label == "Dark theme"
    assert any("Verify Your Research References" in m.value for m in at.markdown)
    assert _button(at, "Start Checking")
    at.toggle[0].set_value(True).run()
    assert not at.exception


def test_about_page_renders():
    at = _app()
    at.radio[0].set_value("About").run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Privacy" in " ".join(s.value for s in at.subheader) and "Crossref" in text


def test_empty_input_is_rejected_and_counter_shown():
    at = _app()
    _button(at, "Start Checking").click().run()
    assert "0/50" in " ".join(m.value for m in at.markdown)
    _button(at, "Verify References").click().run()
    assert any("empty" in e.value for e in at.error)


def test_more_than_50_is_rejected():
    at = _app()
    _button(at, "Start Checking").click().run()
    at.text_area(key="ref_text").set_value("\n".join(f"Reference {i} some text" for i in range(51))).run()
    assert any("limit is 50" in e.value for e in at.error)
    _button(at, "Verify References").click().run()
    assert at.session_state["stage"] == "input"


def test_full_flow_results_details_and_clear(mock_http):
    h.full_ok(mock_http, DOI)
    h.search_endpoints(mock_http)
    at = _app()
    _button(at, "Start Checking").click().run()
    text = GOOD_REF.format(doi=DOI) + "\nSmith, J. (2020). A reference with no identifier in it at all. Journal, 5."
    at.text_area(key="ref_text").set_value(text).run()
    _button(at, "Verify References").click().run()
    assert not at.exception
    assert at.session_state["stage"] == "results"
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Total references"] == "2" and metrics["Matched"] == "1" and metrics["Missing DOI"] == "1"
    assert [d.label for d in at.get("download_button")] == ["⬇ Excel (.xlsx)", "⬇ CSV (.csv)"]
    _button(at, "View Details").click().run()
    assert not at.exception and at.session_state["stage"] == "details"
    assert any("Reference 1" in hd.value for hd in at.header)
    _button(at, "← Back to results").click().run()
    assert at.session_state["stage"] == "results"
    _button(at, "Check new references").click().run()
    _button(at, "Clear All").click().run()
    assert at.text_area(key="ref_text").value == ""


def test_details_of_missing_doi_shows_suggestions_warning(mock_http):
    h.search_endpoints(mock_http, crossref_items=[
        {"DOI": "10.5/c", "title": ["A reference with no identifier in it at all"], "issued": {"date-parts": [[2020]]}}])
    at = _app()
    _button(at, "Start Checking").click().run()
    at.text_area(key="ref_text").set_value("Smith, J. (2020). A reference with no identifier in it at all. Journal, 5.").run()
    _button(at, "Verify References").click().run()
    _button(at, "View Details").click().run()
    assert not at.exception
    assert any("NOT verified" in s.value for s in at.subheader)


def _batch_of(n, mock_http):
    h.search_endpoints(mock_http)
    return "\n".join(f"Author{i}, A. (2020). Reference number {i} with enough text to be a title. Journal of Tests, 5, 1-9."
                     for i in range(n))


def test_results_are_paged_and_explanations_are_expandable(mock_http):
    at = _app()
    _button(at, "Start Checking").click().run()
    at.text_area(key="ref_text").set_value(_batch_of(23, mock_http)).run()
    _button(at, "Verify References").click().run()
    assert not at.exception and at.session_state["stage"] == "results"
    assert len([b for b in at.button if b.label == "View Details"]) == 10        # 10 per page
    assert len(at.expander) >= 10 or len([b for b in at.button if b.label == "Explanation"]) >= 10
    assert any("Page <b>1</b> of <b>3</b>" in m.value for m in at.markdown)
    _button(at, "Next →").click().run()
    assert any("Page <b>2</b> of <b>3</b>" in m.value for m in at.markdown)
    assert at.button(key="view_11") is not None                                  # reference 11 is first on page 2
    _button(at, "Next →").click().run()
    assert len([b for b in at.button if b.label == "View Details"]) == 3
    assert _button(at, "Next →").disabled
    _button(at, "← Previous").click().run()
    assert any("Page <b>2</b> of <b>3</b>" in m.value for m in at.markdown)


def test_connection_test_in_sidebar(mock_http):
    from backend.diagnostics import TEST_DOI
    h.crossref_ok(mock_http, TEST_DOI); h.datacite_ok(mock_http, TEST_DOI); h.handle_ok(mock_http, TEST_DOI)
    at = _app()
    _button(at, "Run connection test").click().run()
    assert not at.exception
    text = " ".join(m.value for m in at.sidebar.markdown)
    assert "Crossref" in text and "DataCite" in text and "doi.org" in text and "✅" in text


def test_find_references_page_renders_without_search():
    at = _app()
    at.radio[0].set_value("Find References").run()
    assert not at.exception
    assert any("Find original research references" in m.value for m in at.markdown)
    assert any(b.label == "Search references" for b in at.button)
