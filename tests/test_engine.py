"""End-to-end engine tests with mocked APIs (scenarios 1-15 of the specification)."""
import time

import responses

from backend.verification_engine import verify_batch
from backend.models import (
    STATUS_DUPLICATE, STATUS_MATCHED, STATUS_MISMATCH, STATUS_MISSING_DOI, STATUS_NOT_FOUND,
    STATUS_PARTIAL, STATUS_TECH_FAIL, STATUS_UNRESOLVED,
)
from tests import helpers as h
from tests.helpers import GOOD_REF

DOI = "10.1234/good.1"


def one(text, mock_http=None):
    return verify_batch(text).results[0]


# 1 ---------------------------------------------------------------
def test_01_existing_valid_doi(mock_http):
    h.full_ok(mock_http, DOI)
    ref = GOOD_REF.format(doi=DOI)
    r = one(ref)
    assert r.status == STATUS_MATCHED and r.primary_source == "Crossref"
    assert r.original == ref                      # original text is unchanged
    assert r.resolver.outcome == "registered" and r.resolver.agency == "Crossref"


# 2 ---------------------------------------------------------------
def test_02_invalid_doi_syntax_makes_no_requests(mock_http):
    r = one("Smith J. (2020). Some title here for testing. J Test. doi:11.1234/abc")
    assert r.status == STATUS_NOT_FOUND
    assert r.errors[0]["code"] == "INVALID_DOI_FORMAT"
    assert len(mock_http.calls) == 0


# 3 ---------------------------------------------------------------
def test_03_unknown_doi(mock_http):
    d = "10.1234/unknown"
    h.crossref_404(mock_http, d); h.datacite_404(mock_http, d); h.handle_404(mock_http, d)
    r = one(f"Smith J. (2020). Some unknown paper title. J Test. https://doi.org/{d}")
    assert r.status == STATUS_NOT_FOUND
    assert r.errors[0]["code"] == "DOI_NOT_FOUND"


# 4 ---------------------------------------------------------------
def test_04_incorrect_title(mock_http):
    h.full_ok(mock_http, DOI, title="Completely different study of glaciers in winter")
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_MISMATCH and "Title" in r.explanation


# 5 ---------------------------------------------------------------
def test_05_incorrect_authors(mock_http):
    h.full_ok(mock_http, DOI, authors=(("Garcia", "Ana"), ("Lopez", "Luis")))
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_MISMATCH and "Authors" in r.explanation


# 6 ---------------------------------------------------------------
def test_06_incorrect_year(mock_http):
    h.full_ok(mock_http, DOI, year=2015)
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_MISMATCH and "Year" in r.explanation and "2015" in r.explanation


# 7 ---------------------------------------------------------------
def test_07_missing_doi_gives_unverified_suggestions(mock_http):
    h.search_endpoints(mock_http, crossref_items=[
        {"DOI": "10.5555/cand", "title": ["Deep learning for reference checking"],
         "author": [{"family": "Smith", "given": "Jane"}], "issued": {"date-parts": [[2020]]}}])
    r = one("Smith, J., & Jones, K. (2020). Deep learning for reference checking. Journal of Testing Science, 5(2), 10-20.")
    assert r.status == STATUS_MISSING_DOI
    assert r.doi == "" and r.doi_normalized == ""           # NEVER auto-assigned
    c = r.candidates[0]
    assert c.doi == "10.5555/cand" and c.title_score >= 90 and "not verified" in c.note
    assert "SUGGESTIONS" in r.explanation


def test_07b_missing_doi_search_failure_is_reported(mock_http):
    h.search_endpoints(mock_http, crossref_status_code=500, datacite_status_code=500)
    r = one("Smith, J. (2020). Some reference without any identifier at all. Journal, 5.")
    assert r.status == STATUS_MISSING_DOI and r.search_errors and not r.candidates


# 8 + 9 -----------------------------------------------------------
def test_08_duplicate_doi_and_09_duplicate_reference(mock_http):
    h.full_ok(mock_http, DOI)
    a = GOOD_REF.format(doi=DOI)
    b = "Another formatting: Smith J, Jones K. Deep learning for reference checking, 2020. doi:" + DOI.upper()
    res = verify_batch(a + "\n" + b + "\n" + a).results
    assert res[0].status == STATUS_MATCHED and "Repeated" in res[0].flags[0]
    assert res[1].status == STATUS_DUPLICATE and res[1].duplicate_of == 1 and res[1].base_status
    assert res[2].status == STATUS_DUPLICATE
    assert "same DOI" in res[1].explanation or "same DOI" in " ".join(res[1].duplicate_reasons)


def test_09_duplicate_reference_without_doi(mock_http):
    h.search_endpoints(mock_http)
    t = "Smith, J. (2020). A paper with no identifier whatsoever. Journal of Nothing, 5, 1-9."
    res = verify_batch(t + "\n" + t.replace("Smith, J.", "[2] Smith J")).results
    assert res[1].status == STATUS_DUPLICATE


# 10 --------------------------------------------------------------
def test_10_crossref_failure_is_not_invalid(mock_http):
    h.crossref_status(mock_http, DOI, 503); h.datacite_404(mock_http, DOI); h.handle_ok(mock_http, DOI)
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_TECH_FAIL and r.status != STATUS_NOT_FOUND
    assert any(e["code"] == "HTTP_ERROR" and e["source"] == "Crossref" for e in r.errors)
    assert "NOT mean the DOI is invalid" in r.explanation


# 11 --------------------------------------------------------------
def test_11_datacite_failure_with_crossref_found(mock_http):
    h.crossref_ok(mock_http, DOI); h.datacite_status(mock_http, DOI, 500); h.handle_ok(mock_http, DOI)
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_MATCHED
    assert any("DataCite could not be checked" in n for n in r.registry_notes)


def test_11b_datacite_failure_and_crossref_not_found_is_technical(mock_http):
    h.crossref_404(mock_http, DOI); h.datacite_status(mock_http, DOI, 500); h.handle_404(mock_http, DOI)
    assert one(GOOD_REF.format(doi=DOI)).status == STATUS_TECH_FAIL


# 12 --------------------------------------------------------------
def test_12_resolver_timeout_does_not_invalidate(mock_http):
    h.crossref_404(mock_http, DOI); h.datacite_404(mock_http, DOI); h.handle_timeout(mock_http, DOI)
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_TECH_FAIL
    assert any(e["code"] == "API_TIMEOUT" for e in r.errors)


def test_12b_resolver_timeout_but_registry_found(mock_http):
    h.crossref_ok(mock_http, DOI); h.datacite_404(mock_http, DOI); h.handle_timeout(mock_http, DOI)
    assert one(GOOD_REF.format(doi=DOI)).status == STATUS_MATCHED


# 13 --------------------------------------------------------------
def test_13_partial_metadata(mock_http):
    h.crossref_ok(mock_http, DOI, authors=(), year=None); h.datacite_404(mock_http, DOI); h.handle_ok(mock_http, DOI)
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_PARTIAL
    assert any(e["code"] == "INCOMPLETE_METADATA" for e in r.errors)


def test_13b_registered_elsewhere_is_partial(mock_http):
    h.crossref_404(mock_http, DOI); h.datacite_404(mock_http, DOI); h.handle_ok(mock_http, DOI, agency="mEDRA")
    r = one(GOOD_REF.format(doi=DOI))
    assert r.status == STATUS_PARTIAL and "mEDRA" in r.explanation


def test_unresolved_when_registry_knows_but_doi_org_does_not(mock_http):
    h.crossref_ok(mock_http, DOI); h.datacite_404(mock_http, DOI); h.handle_404(mock_http, DOI)
    assert one(GOOD_REF.format(doi=DOI)).status == STATUS_UNRESOLVED


def test_registry_disagreement_is_reported_not_hidden(mock_http):
    h.crossref_ok(mock_http, DOI)
    h.datacite_ok(mock_http, DOI, title="Entirely different dataset title", creators=(("Other", "Person"),), year=2011)
    h.handle_ok(mock_http, DOI)
    r = one(GOOD_REF.format(doi=DOI))
    assert "Registry disagreement" in r.flags
    assert set(r.checks) == {"Crossref", "DataCite"}          # both sources are shown
    assert any(e["code"] == "REGISTRY_DISAGREEMENT" for e in r.errors)


# 14 + 15 ---------------------------------------------------------
def _batch(n):
    lines = []
    for i in range(n):
        d = f"10.1234/batch.{i}"
        h_title = f"Study number {i} on reference validation methods"
        h.crossref_ok(_batch.rsps, d, title=h_title, authors=((f"Author{i}", "A"),), year=2000 + (i % 20))
        h.datacite_404(_batch.rsps, d)
        h.handle_ok(_batch.rsps, d)
        lines.append(f"Author{i}, A. ({2000 + (i % 20)}). {h_title}. Journal of Testing Science, 5, 1-9. https://doi.org/{d}")
    return "\n".join(lines)


def test_14_batch_of_20(mock_http):
    _batch.rsps = mock_http
    out = verify_batch(_batch(20))
    assert len(out.results) == 20 and out.summary[STATUS_MATCHED] == 20


def test_15_batch_of_50_processed_independently_and_fast(mock_http):
    _batch.rsps = mock_http
    text = _batch(50)
    # break two of them to prove independence
    h.crossref_status(mock_http, "10.1234/batch.7", 500)
    t0 = time.perf_counter()
    out = verify_batch(text)
    assert time.perf_counter() - t0 < 60
    assert len(out.results) == 50 and out.summary["Total"] == 50
    assert sum(out.summary[s] for s in out.summary if s != "Total") == 50
    assert out.summary[STATUS_MATCHED] >= 49


def test_progress_steps_are_real(mock_http):
    h.full_ok(mock_http, DOI)
    events = []
    verify_batch(GOOD_REF.format(doi=DOI), progress=lambda s, st, d: events.append((s, st)))
    keys = [s for s, st in events if st == "done" or st == "skipped"]
    assert keys == ["extract_refs", "extract_doi", "crossref", "datacite", "resolve", "search", "compare", "report"]


def test_unexpected_crash_in_one_reference_does_not_stop_batch(mock_http, monkeypatch):
    h.full_ok(mock_http, DOI)
    import backend.verification_engine as eng
    real = eng.assess_reference
    def boom(res, *a, **k):
        if res.index == 1:
            raise RuntimeError("boom")
        return real(res, *a, **k)
    monkeypatch.setattr(eng, "assess_reference", boom)
    ref = GOOD_REF.format(doi=DOI)
    res = verify_batch(ref + "\n" + "Other, B. (2020). Deep learning for reference checking. Journal of Testing Science, 5(2), 10-20. doi:" + DOI + "x").results
    assert res[0].status == STATUS_TECH_FAIL and res[0].errors[-1]["code"] == "INTERNAL_ERROR"
    assert res[1].status != ""
