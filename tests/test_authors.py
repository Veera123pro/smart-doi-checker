"""Author comparison: organisations, acronyms, et al., initials, missing authors."""
from backend.crossref_service import parse_work
from backend.datacite_service import parse_record
from backend.metadata_comparator import check_authors, first_author_found, is_organisation
from backend.models import Author, Metadata


def meta(authors):
    return Metadata(source="Crossref", doi="10.1/x", title="T", authors=authors, year=2020)


def person(family, given=""):
    return Author(family, given, f"{family}, {given}" if given else family)


ADA = Author("American Diabetes Association", "", "American Diabetes Association", is_org=True)


def test_corporate_author_in_full():
    ref = "American Diabetes Association. (2020). Standards of medical care in diabetes. Diabetes Care, 43."
    c = check_authors(ref, meta([ADA]))
    assert c.outcome == "match" and c.items[0]["kind"] == "organisation"


def test_corporate_author_as_acronym():
    ref = "ADA (2020). Standards of medical care in diabetes. Diabetes Care, 43."
    c = check_authors(ref, meta([ADA]))
    assert c.outcome == "match" and c.items[0]["note"] == "matched by acronym"


def test_corporate_author_missing_is_mismatch_with_help():
    ref = "World Health Organization. (2020). Something else entirely. WHO Press."
    c = check_authors(ref, meta([ADA]))
    assert c.outcome == "mismatch" and "acronym" in c.detail


def test_org_detected_without_flag():
    assert is_organisation(Author("Cochrane Collaboration", "", "Cochrane Collaboration"))
    assert not is_organisation(person("Smith", "Jane"))
    assert not is_organisation(person("Garcia Lopez"))      # two words but no organisation word


def test_et_al_needs_only_first_author():
    authors = [person("Smith", "Jane"), person("Jones", "Kim"), person("Lee", "Soo")]
    ref = "Smith J, et al. (2020). A title about something. J Test 5:1."
    c = check_authors(ref, meta(authors))
    assert c.outcome == "match" and "et al" in c.detail
    # without et al. the same short list is NOT enough (only 1 of 3)
    c2 = check_authors("Smith J. (2020). A title about something. J Test 5:1.", meta(authors))
    assert c2.outcome == "mismatch"


def test_et_al_with_wrong_first_author_is_still_mismatch():
    authors = [person("Garcia", "Ana"), person("Jones", "Kim")]
    c = check_authors("Smith J, et al. (2020). A title about something. J Test.", meta(authors))
    assert c.outcome == "mismatch"


def test_initials_formats_all_match():
    authors = [person("Smith", "Jane Marie")]
    for ref in ("Smith, J. M. (2020). T about things. J.", "J. M. Smith (2020). T about things. J.",
                "Smith JM. T about things. J. 2020", "Jane Smith (2020). T about things. J."):
        c = check_authors(ref, meta(authors))
        assert c.outcome == "match", ref
        assert c.items[0]["status"] == "found", ref


def test_different_initials_are_reported_but_not_a_failure():
    c = check_authors("Smith, K. (2020). T about things in general. J.", meta([person("Smith", "Jane")]))
    assert c.outcome == "match"
    assert c.items[0]["status"] == "found (initials differ)" and "initials differ" in c.detail


def test_reference_without_authors_is_unknown_not_mismatch():
    c = check_authors("(2020). A title about something. Journal of Tests, 5, 1-9.", meta([person("Smith", "Jane")]))
    assert c.outcome == "unknown" and "does not seem to list any authors" in c.detail


def test_registry_without_authors_is_unknown():
    c = check_authors("Smith J. (2020). T.", meta([]))
    assert c.outcome == "unknown" and "lists no authors" in c.detail


def test_per_author_items_reported():
    authors = [person("Smith", "Jane"), person("Garcia", "Ana"), person("Jones", "Kim")]
    c = check_authors("Smith J, Jones K. (2020). A title about something. J.", meta(authors))
    assert [i["status"] for i in c.items] == ["found", "not found", "found"]
    assert c.outcome == "match"          # 2 of 3 = 0.67 >= 0.66, same order


def test_hyphenated_and_accented_names():
    c = check_authors("Dupont-Martin, É. (2020). T about things. J.", meta([person("Dupont-Martin", "Émile")]))
    assert c.outcome == "match"


def test_first_author_helper_for_candidates():
    assert first_author_found("Smith J. (2020).", meta([person("Smith", "Jane")])) is True
    assert first_author_found("Garcia A. (2020).", meta([person("Smith", "Jane")])) is False
    assert first_author_found("x", meta([])) is None


def test_crossref_organisation_author_parsed():
    m = parse_work({"DOI": "10.1/x", "title": ["T"], "author": [{"name": "American Diabetes Association", "sequence": "first"},
                                                                 {"family": "Smith", "given": "J"}]})
    assert m.authors[0].is_org and not m.authors[1].is_org


def test_datacite_organisation_author_parsed():
    m = parse_record({"id": "10.1/x", "attributes": {"doi": "10.1/x", "creators": [
        {"name": "DataCite Metadata Working Group", "nameType": "Organizational"},
        {"name": "Miller, Elizabeth", "nameType": "Personal", "givenName": "Elizabeth", "familyName": "Miller"}]}})
    assert m.authors[0].is_org and not m.authors[1].is_org


def test_corporate_author_is_not_mismatched_when_committee_members_are_omitted():
    authors = [ADA, person("Bajaj", "Mandeep"), person("McCoy", "Rozalina") ]
    ref = ("American Diabetes Association Professional Practice Committee. "
           "Diagnosis and classification of diabetes. Diabetes Care. 2026.")
    c = check_authors(ref, meta(authors))
    assert c.outcome == "match"
    assert "corporate/committee author" in c.detail
