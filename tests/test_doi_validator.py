import pytest

from backend.doi_extractor import clean_doi, extract_doi
from backend.doi_validator import validate_doi


@pytest.mark.parametrize("text,expected", [
    ("see https://doi.org/10.1038/nature14539 for details", "10.1038/nature14539"),
    ("http://dx.doi.org/10.1016/j.cell.2020.01.001.", "10.1016/j.cell.2020.01.001"),
    ("doi:10.1000/xyz123, next", "10.1000/xyz123"),
    ("DOI: 10.1000/xyz123", "10.1000/xyz123"),
    ("plain 10.5281/zenodo.12345", "10.5281/zenodo.12345"),
    ("(https://doi.org/10.1234/abc)", "10.1234/abc"),
    ("[doi:10.1234/abc]", "10.1234/abc"),
    ('"10.1234/abc";', "10.1234/abc"),
    ("10.1002/(SICI)1097-4571(199806)49:8<693::AID-ASI4>3.0.CO;2-O.", "10.1002/(SICI)1097-4571(199806)49:8<693::AID-ASI4>3.0.CO;2-O"),
    ("https://doi.org/10.1000%2Fabc", "10.1000/abc"),
    ("10.1000.10/sub-prefix", "10.1000.10/sub-prefix"),
])
def test_extraction_forms(text, expected):
    r = extract_doi(text)
    assert r.doi == expected
    assert validate_doi(r.doi).valid


def test_valid_suffix_is_not_truncated():
    assert extract_doi("doi:10.1016/S0140-6736(20)30183-5").doi == "10.1016/S0140-6736(20)30183-5"


def test_no_doi():
    assert not extract_doi("Just a reference without any identifier. 2020.").found


def test_loose_marker_flags_malformed_doi():
    r = extract_doi("Some paper. doi:11.1234/abc")
    assert r.found and r.loose


def test_doi_word_without_number_is_ignored():
    assert not extract_doi("DOI: not available").found


def test_second_doi_is_kept_as_other():
    r = extract_doi("10.1000/first and 10.2000/second")
    assert r.doi == "10.1000/first" and r.other_dois == ["10.2000/second"]


def test_clean_doi_unbalanced_bracket():
    assert clean_doi("10.1/abc)") == "10.1/abc"
    assert clean_doi("10.1/a(b)") == "10.1/a(b)"


@pytest.mark.parametrize("doi", ["10.1038/nature14539", "10.12345678/abc-DEF_1", "10.1000.5/x"])
def test_valid_syntax(doi):
    v = validate_doi(doi)
    assert v.valid and v.normalized == doi.lower()


@pytest.mark.parametrize("doi", ["", "  ", "11.1234/abc", "10.12/abc", "10.1234", "10.1234/", "10.1234/a b", "10.1234/a\x00b"])
def test_invalid_syntax(doi):
    v = validate_doi(doi)
    assert not v.valid and v.reason
