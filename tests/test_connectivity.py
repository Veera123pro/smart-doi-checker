"""Error detail, circuit breaker and connection test."""
import requests
import responses

from backend import crossref_service, diagnostics, http_client
from backend.http_client import encode_doi
from backend.verification_engine import verify_batch
from config import settings
from tests import helpers as h


def test_timeout_message_names_exception_and_host(mock_http):
    h.crossref_timeout(mock_http, "10.1234/a")
    r = crossref_service.fetch_work("10.1234/a")
    assert r.error_code == "API_TIMEOUT"
    assert "Timeout" in r.error_message and "api.crossref.org" in r.error_message


def test_connection_error_message_is_informative(mock_http):
    url = f"{h.CR}/works/{encode_doi('10.1234/b')}"
    mock_http.add(responses.GET, url, body=requests.ConnectionError("Name or service not known"))
    r = crossref_service.fetch_work("10.1234/b")
    assert r.error_code == "NETWORK_FAILURE"
    assert "ConnectionError" in r.error_message and "Name or service not known" in r.error_message


def test_http_403_is_reported_with_status(mock_http):
    h.crossref_status(mock_http, "10.1234/c", 403)
    r = crossref_service.fetch_work("10.1234/c")
    assert r.error_code == "HTTP_ERROR" and "403" in r.error_message


def test_circuit_breaker_stops_waiting_for_a_dead_host(mock_http):
    for i in range(10):
        h.crossref_timeout(mock_http, f"10.1234/dead.{i}")
    results = [crossref_service.fetch_work(f"10.1234/dead.{i}") for i in range(10)]
    assert all(r.outcome == "error" and r.error_code == "API_TIMEOUT" for r in results)
    calls = len(mock_http.calls)
    # 4 lookups x 3 attempts reach the network, the remaining 6 are skipped immediately
    assert calls == settings.CIRCUIT_BREAKER_FAILURES * (settings.MAX_RETRIES + 1)
    assert "Skipped" in results[-1].error_message


def test_breaker_never_turns_a_skip_into_invalid(mock_http):
    refs = []
    for i in range(8):
        d = f"10.1234/dead.{i}"
        h.crossref_timeout(mock_http, d); h.datacite_404(mock_http, d); h.handle_ok(mock_http, d)
        refs.append(f"Author{i}, A. (2020). A title about subject number {i} in detail. J Test, 5, 1-9. doi:{d}")
    out = verify_batch("\n".join(refs))
    assert all(r.status == "Unverifiable – Technical Failure" for r in out.results)


def test_success_and_not_found_reset_the_breaker(mock_http):
    h.crossref_timeout(mock_http, "10.1234/x1"); h.crossref_timeout(mock_http, "10.1234/x2")
    crossref_service.fetch_work("10.1234/x1"); crossref_service.fetch_work("10.1234/x2")
    h.crossref_ok(mock_http, "10.1234/ok")
    assert crossref_service.fetch_work("10.1234/ok").outcome == "found"
    st = http_client._breaker["api.crossref.org"]
    assert st["fails"] == 0 and st["open_until"] == 0.0


def test_batch_resets_breaker(mock_http):
    http_client._breaker["api.crossref.org"] = {"fails": 99, "open_until": 9e12,
                                                "last": http_client.HttpResult("timeout", error="x")}
    h.full_ok(mock_http, "10.1234/fresh")
    out = verify_batch(h.GOOD_REF.format(doi="10.1234/fresh"))
    assert out.results[0].status == "Valid and Matched"


def test_diagnostics_all_reachable(mock_http):
    d = diagnostics.TEST_DOI
    h.crossref_ok(mock_http, d); h.datacite_ok(mock_http, d); h.handle_ok(mock_http, d)
    rows = diagnostics.run_connectivity_check()
    assert [r["service"] for r in rows] == ["Crossref", "DataCite", "doi.org"]
    assert all(r["ok"] for r in rows)


def test_diagnostics_shows_real_error_and_does_not_retry(mock_http):
    d = diagnostics.TEST_DOI
    h.crossref_timeout(mock_http, d)
    h.datacite_status(mock_http, d, 403)
    rows = diagnostics.run_connectivity_check()
    crossref, datacite, doi_org = rows
    assert not crossref["ok"] and crossref["outcome"] == "timeout"
    assert datacite["http_status"] == 403
    assert not doi_org["ok"] and "ConnectionError" in doi_org["message"]
    assert len(mock_http.calls) == 3          # exactly one request per service: no retries
