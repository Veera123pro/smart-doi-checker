import responses

from backend import crossref_service
from backend.http_client import encode_doi
from tests import helpers as h

DOI = "10.1234/test.1"


def test_found_parses_all_fields(mock_http):
    h.crossref_ok(mock_http, DOI)
    r = crossref_service.fetch_work(DOI)
    m = r.metadata
    assert r.outcome == "found" and m.source == "Crossref"
    assert m.title == "Deep learning for reference checking"
    assert [a.family for a in m.authors] == ["Smith", "Jones"]
    assert (m.year, m.container, m.volume, m.issue, m.pages) == (2020, "Journal of Testing Science", "5", "2", "10-20")


def test_404_is_not_found_not_error(mock_http):
    h.crossref_404(mock_http, DOI)
    r = crossref_service.fetch_work(DOI)
    assert r.outcome == "not_found"


def test_timeout_is_error_and_retried(mock_http):
    h.crossref_timeout(mock_http, DOI)
    r = crossref_service.fetch_work(DOI)
    assert r.outcome == "error" and r.error_code == "API_TIMEOUT"
    assert len(mock_http.calls) == 3          # 1 try + 2 retries


def test_rate_limit(mock_http):
    h.crossref_status(mock_http, DOI, 429, {"Retry-After": "2"})
    r = crossref_service.fetch_work(DOI)
    assert r.outcome == "error" and r.error_code == "API_RATE_LIMIT"


def test_server_error_and_unregistered_url_network_failure(mock_http):
    h.crossref_status(mock_http, DOI, 503)
    assert crossref_service.fetch_work(DOI).error_code == "HTTP_ERROR"
    assert crossref_service.fetch_work("10.9999/unregistered").error_code == "NETWORK_FAILURE"


def test_retry_then_success(mock_http):
    url = f"{h.CR}/works/{encode_doi(DOI)}"
    mock_http.add(responses.GET, url, status=500, body="x")
    mock_http.add(responses.GET, url, json={"message": {"DOI": DOI, "title": ["T"]}}, status=200)
    assert crossref_service.fetch_work(DOI).outcome == "found"


def test_cache_prevents_second_request(mock_http):
    h.crossref_ok(mock_http, DOI)
    crossref_service.fetch_work(DOI)
    crossref_service.fetch_work(DOI.upper())
    assert len(mock_http.calls) == 1


def test_errors_are_not_cached(mock_http):
    h.crossref_status(mock_http, DOI, 503)
    crossref_service.fetch_work(DOI)
    n = len(mock_http.calls)
    crossref_service.fetch_work(DOI)
    assert len(mock_http.calls) > n


def test_partial_record_has_missing_fields(mock_http):
    h.crossref_ok(mock_http, DOI, title="", authors=(), year=None)
    m = crossref_service.fetch_work(DOI).metadata
    assert set(m.missing_core_fields()) == {"title", "authors", "year"}


def test_mailto_added_when_configured(mock_http, monkeypatch):
    monkeypatch.setenv("DOI_CHECKER_CONTACT_EMAIL", "me@example.org")
    h.crossref_ok(mock_http, DOI)
    crossref_service.fetch_work(DOI)
    assert "mailto=me%40example.org" in mock_http.calls[0].request.url
    assert "mailto:me@example.org" in mock_http.calls[0].request.headers["User-Agent"]


def test_search_works(mock_http):
    mock_http.add(responses.GET, f"{h.CR}/works", status=200, json={"message": {"items": [
        {"DOI": "10.1/x", "title": ["Some Title"], "author": [{"family": "Li", "given": "A"}], "issued": {"date-parts": [[2019]]}}]}})
    r = crossref_service.search_works("some title li 2019")
    assert r.outcome == "ok" and r.candidates[0].doi == "10.1/x"
