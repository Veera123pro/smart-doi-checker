"""
Helpers that register FAKE API answers for unit tests.
The fake data below is used ONLY inside tests; the application itself never
invents metadata.
"""
import re

import requests
import responses

from backend.http_client import encode_doi

CR = "https://api.crossref.org"
DC = "https://api.datacite.org"
DO = "https://doi.org"


def crossref_ok(rsps, doi, title="Deep learning for reference checking", authors=(("Smith", "Jane"), ("Jones", "Kim")),
                year=2020, container="Journal of Testing Science", volume="5", issue="2", page="10-20"):
    msg = {
        "DOI": doi, "title": [title] if title else [],
        "author": [{"family": f, "given": g} for f, g in authors],
        "issued": {"date-parts": [[year]]} if year else {"date-parts": [[None]]},
        "container-title": [container] if container else [],
        "volume": volume, "issue": issue, "page": page, "publisher": "Test Press", "type": "journal-article",
    }
    rsps.add(responses.GET, f"{CR}/works/{encode_doi(doi)}", json={"status": "ok", "message": msg}, status=200)


def crossref_404(rsps, doi):
    rsps.add(responses.GET, f"{CR}/works/{encode_doi(doi)}", body="Resource not found.", status=404)


def crossref_status(rsps, doi, status, headers=None):
    rsps.add(responses.GET, f"{CR}/works/{encode_doi(doi)}", body="x", status=status, headers=headers or {})


def crossref_timeout(rsps, doi):
    rsps.add(responses.GET, f"{CR}/works/{encode_doi(doi)}", body=requests.Timeout("slow"))


def datacite_ok(rsps, doi, title="A research dataset on testing", creators=(("Nguyen", "An"),), year=2021,
                container=None, publisher="Zenodo"):
    attrs = {
        "doi": doi.lower(),
        "creators": [{"name": f"{f}, {g}", "givenName": g, "familyName": f, "nameType": "Personal"} for f, g in creators],
        "titles": [{"title": title}] if title else [],
        "publisher": publisher, "publicationYear": year,
        "container": container or {}, "types": {"resourceTypeGeneral": "Dataset"},
    }
    rsps.add(responses.GET, f"{DC}/dois/{encode_doi(doi)}", json={"data": {"id": doi.lower(), "attributes": attrs}}, status=200)


def datacite_404(rsps, doi):
    rsps.add(responses.GET, f"{DC}/dois/{encode_doi(doi)}", json={"errors": [{"status": "404"}]}, status=404)


def datacite_status(rsps, doi, status):
    rsps.add(responses.GET, f"{DC}/dois/{encode_doi(doi)}", body="x", status=status)


def handle_ok(rsps, doi, agency="Crossref", url="https://publisher.example/article"):
    rsps.add(responses.GET, f"{DO}/api/handles/{encode_doi(doi)}",
             json={"responseCode": 1, "handle": doi, "values": [{"index": 1, "type": "URL", "data": {"format": "string", "value": url}}]},
             status=200)
    rsps.add(responses.GET, f"{DO}/doiRA/{encode_doi(doi)}", json=[{"DOI": doi, "RA": agency}], status=200)


def handle_404(rsps, doi):
    rsps.add(responses.GET, f"{DO}/api/handles/{encode_doi(doi)}", json={"responseCode": 100, "handle": doi}, status=404)
    rsps.add(responses.GET, f"{DO}/doiRA/{encode_doi(doi)}", json=[{"DOI": doi, "status": "DOI does not exist"}], status=200)


def handle_timeout(rsps, doi):
    rsps.add(responses.GET, f"{DO}/api/handles/{encode_doi(doi)}", body=requests.Timeout("slow"))
    rsps.add(responses.GET, f"{DO}/doiRA/{encode_doi(doi)}", body=requests.Timeout("slow"))


def search_endpoints(rsps, crossref_items=None, datacite_items=None, crossref_status_code=200, datacite_status_code=200):
    rsps.add(responses.GET, f"{CR}/works", json={"status": "ok", "message": {"items": crossref_items or []}},
             status=crossref_status_code)
    rsps.add(responses.GET, f"{DC}/dois", json={"data": datacite_items or []}, status=datacite_status_code)


def full_ok(rsps, doi, **kw):
    """A DOI that every service knows (Crossref record + resolves)."""
    crossref_ok(rsps, doi, **kw)
    datacite_404(rsps, doi)
    handle_ok(rsps, doi)


GOOD_REF = ("Smith, J., & Jones, K. (2020). Deep learning for reference checking. "
            "Journal of Testing Science, 5(2), 10-20. https://doi.org/{doi}")
