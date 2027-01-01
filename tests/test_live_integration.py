"""
A SMALL number of controlled checks against the REAL services.
They are skipped by default so the normal test run never depends on the internet.

Run them with:   RUN_LIVE=1 python -m pytest tests/test_live_integration.py -v
(Windows PowerShell:  $env:RUN_LIVE=1; python -m pytest tests/test_live_integration.py -v)
"""
import pytest

from backend import crossref_service, datacite_service, doi_resolver
from backend.verification_engine import verify_batch
from backend.models import STATUS_MATCHED, STATUS_NOT_FOUND, STATUS_TECH_FAIL

pytestmark = pytest.mark.live

# A well-known Crossref DOI (LeCun, Bengio, Hinton - "Deep learning", Nature, 2015)
CROSSREF_DOI = "10.1038/nature14539"


def test_live_crossref_record():
    r = crossref_service.fetch_work(CROSSREF_DOI)
    assert r.outcome == "found", r
    assert "deep learning" in r.metadata.title.lower()
    assert r.metadata.year == 2015


def test_live_resolver_registered_and_agency():
    r = doi_resolver.resolve_doi(CROSSREF_DOI)
    assert r.outcome == "registered" and r.agency == "Crossref"


def test_live_made_up_doi_is_not_registered():
    r = doi_resolver.resolve_doi("10.9999/this-doi-should-not-exist-123456")
    assert r.outcome == "not_registered"


def test_live_datacite_search_returns_real_records():
    s = datacite_service.search_records("climate data")
    assert s.outcome == "ok" and s.candidates
    first = s.candidates[0].doi
    # the single-record lookup of a DOI found by search must work too
    assert datacite_service.fetch_record(first).outcome == "found"


def test_live_end_to_end_batch():
    ref = ("LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521(7553), 436-444. "
           "https://doi.org/10.1038/nature14539")
    fake = "Nobody, A. (2001). A paper that does not exist. Journal of Nothing. doi:10.9999/this-doi-should-not-exist-123456"
    out = verify_batch(ref + "\n" + fake)
    assert out.results[0].status == STATUS_MATCHED
    assert out.results[1].status in (STATUS_NOT_FOUND, STATUS_TECH_FAIL)
