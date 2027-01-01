import responses

from backend import datacite_service, doi_resolver
from tests import helpers as h

DOI = "10.5281/zenodo.999"


def test_found_parses_fields(mock_http):
    h.datacite_ok(mock_http, DOI, container={"title": "Repo Journal", "volume": "3", "firstPage": "1", "lastPage": "9"})
    r = datacite_service.fetch_record(DOI)
    m = r.metadata
    assert r.outcome == "found" and m.source == "DataCite"
    assert m.title == "A research dataset on testing" and m.year == 2021
    assert m.authors[0].family == "Nguyen"
    assert (m.container, m.volume, m.pages, m.publisher, m.work_type) == ("Repo Journal", "3", "1-9", "Zenodo", "Dataset")


def test_publisher_object_and_organisation_creator(mock_http):
    mock_http.add(responses.GET, f"{h.DC}/dois/{DOI}", status=200, json={"data": {"id": DOI, "attributes": {
        "doi": DOI, "creators": [{"name": "DataCite Metadata Working Group", "nameType": "Organizational"}],
        "titles": [{"title": "Schema"}], "publisher": {"name": "DataCite"}, "publicationYear": "2019"}}})
    m = datacite_service.fetch_record(DOI).metadata
    assert m.publisher == "DataCite" and m.year == 2019
    assert m.authors[0].family == "DataCite Metadata Working Group"


def test_404_not_found(mock_http):
    h.datacite_404(mock_http, DOI)
    assert datacite_service.fetch_record(DOI).outcome == "not_found"


def test_api_failure_is_error_not_invalid(mock_http):
    h.datacite_status(mock_http, DOI, 500)
    r = datacite_service.fetch_record(DOI)
    assert r.outcome == "error" and r.error_code == "HTTP_ERROR"


def test_search_strips_special_characters(mock_http):
    mock_http.add(responses.GET, f"{h.DC}/dois", status=200, json={"data": []})
    datacite_service.search_records('Title: "with (odd) syntax"')
    url = mock_http.calls[0].request.url
    assert "%22" not in url and "%28" not in url


# ---- doi.org resolver (same file keeps registry tests together)
def test_resolver_registered(mock_http):
    h.handle_ok(mock_http, DOI, agency="DataCite")
    r = doi_resolver.resolve_doi(DOI)
    assert r.outcome == "registered" and r.agency == "DataCite" and r.target_url.startswith("https://")


def test_resolver_not_registered(mock_http):
    h.handle_404(mock_http, DOI)
    assert doi_resolver.resolve_doi(DOI).outcome == "not_registered"


def test_resolver_timeout_is_error(mock_http):
    h.handle_timeout(mock_http, DOI)
    r = doi_resolver.resolve_doi(DOI)
    assert r.outcome == "error" and r.error_code == "API_TIMEOUT"


def test_resolver_no_url(mock_http):
    mock_http.add(responses.GET, f"{h.DO}/api/handles/{DOI}", json={"responseCode": 200}, status=200)
    mock_http.add(responses.GET, f"{h.DO}/doiRA/{DOI}", json=[{"DOI": DOI, "RA": "DataCite"}], status=200)
    assert doi_resolver.resolve_doi(DOI).outcome == "no_url"
