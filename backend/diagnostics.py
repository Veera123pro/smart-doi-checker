"""
backend/diagnostics.py
----------------------
A quick "can this computer reach the services?" test (the app version of
the manual PowerShell tests). One request per service, NO retries, so it
finishes quickly and shows the real error.

It uses a well-known public DOI; no pasted reference text is ever sent.
"""
from backend import http_client
from backend.http_client import encode_doi
from config import settings

TEST_DOI = "10.1371/journal.pbio.2005143"


def _targets():
    d = encode_doi(TEST_DOI)
    params = {"mailto": settings.contact_email()} if settings.contact_email() else None
    return [
        ("Crossref", f"{settings.CROSSREF_BASE_URL}/works/{d}", params),
        ("DataCite", f"{settings.DATACITE_BASE_URL}/dois/{d}", None),
        ("doi.org", f"{settings.DOI_BASE_URL}/api/handles/{d}", None),
    ]


def run_connectivity_check() -> list:
    """Return [{service, ok, outcome, http_status, seconds, message}]"""
    http_client.reset_circuit_breaker()
    rows = []
    for service, url, params in _targets():
        res = http_client.get_json(url, params=params, retries=0, use_breaker=False)
        ok = res.outcome == "ok"
        if ok:
            message = "Reachable – a valid answer was received."
        elif res.outcome == "not_found":
            message = "Reachable, but the test record was not found (unexpected)."
        else:
            message = res.error or res.outcome
        rows.append({"service": service, "ok": ok, "outcome": res.outcome,
                     "http_status": res.status_code, "seconds": res.seconds, "message": message})
    return rows
