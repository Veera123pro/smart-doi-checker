from backend.metadata_comparator import (
    check_authors, check_doi, check_journal, check_title, check_year, compare_registries, normalize,
)
from backend.models import Author, Metadata
from backend.reference_parser import find_years, guess_title, parse_reference, strip_identifiers

REF = "Smith, J., & Jones, K. (2020). Deep learning for reference checking. Journal of Testing Science, 5(2), 10-20."


def meta(**kw):
    base = dict(source="Crossref", doi="10.1/x", title="Deep learning for reference checking",
                authors=[Author("Smith", "Jane", "Smith, Jane"), Author("Jones", "Kim", "Jones, Kim")],
                year=2020, container="Journal of Testing Science")
    base.update(kw)
    return Metadata(**base)


def test_title_match_and_mismatch():
    assert check_title(REF, meta()).outcome == "match"
    wrong = check_title(REF, meta(title="Quantum gravity in anisotropic universes"))
    assert wrong.outcome == "mismatch" and ("not found" in wrong.detail or "Missing title words" in wrong.detail)


def test_title_close_but_different():
    c = check_title(REF, meta(title="Deep learning for reference checkers and validators"))
    assert c.outcome == "mismatch"


def test_title_with_subtitle_and_html_tags():
    c = check_title(REF, meta(title="<i>Deep learning for reference checking</i>: a long subtitle nobody cites"))
    assert c.outcome == "match"


def test_title_missing_in_record_is_unknown():
    assert check_title(REF, meta(title="")).outcome == "unknown"


def test_authors_match_mismatch_order():
    assert check_authors(REF, meta()).outcome == "match"
    assert check_authors(REF, meta(authors=[Author("Garcia", "", "Garcia"), Author("Lopez", "", "Lopez")])).outcome == "mismatch"
    swapped = meta(authors=[Author("Jones", "", "Jones"), Author("Smith", "", "Smith")])
    c = check_authors(REF, swapped)
    assert c.outcome == "mismatch" and "order" in c.detail


def test_author_accents_and_small_typo():
    ref = "Müller, H., Nguyen, T. (2018). Some title about physical things. Phys Rev."
    assert check_authors(ref, meta(authors=[Author("Muller", "", ""), Author("Nguyen", "", "")])).outcome == "match"
    typo = "Schneidar, P. (2018). Some title about physical things. Phys Rev."
    assert check_authors(typo, meta(authors=[Author("Schneider", "", "")])).outcome == "match"


def test_year_check():
    assert check_year(REF, meta()).outcome == "match"
    bad = check_year(REF, meta(year=2022))
    assert bad.outcome == "mismatch" and "2020" in bad.detail and "2022" in bad.detail
    off1 = check_year(REF, meta(year=2021))
    assert "one year" in off1.detail or "one-year" in off1.detail
    assert check_year("No year here at all", meta()).outcome == "unknown"
    assert check_year(REF, meta(year=None)).outcome == "unknown"


def test_journal_check_and_abbreviation():
    assert check_journal(REF, meta()).outcome == "match"
    abbr = "Smith J. (2020). Something. J Chem Phys. 5, 1."
    assert check_journal(abbr, meta(container="The Journal of Chemical Physics")).outcome == "match"
    assert check_journal(REF, meta(container="Annals of Unrelated Botany")).outcome == "mismatch"
    assert check_journal(REF, meta(container="")).outcome == "unknown"


def test_doi_check():
    assert check_doi("10.1/x", meta(doi="10.1/X")).outcome == "match"
    assert check_doi("10.1/x", meta(doi="10.2/y")).outcome == "mismatch"


def test_registry_disagreement():
    a = meta(source="Crossref")
    assert compare_registries(a, meta(source="DataCite")) == []
    d = compare_registries(a, meta(source="DataCite", year=2015, title="A totally different title"))
    assert len(d) == 2


def test_parser_helpers():
    primary, years = find_years("Smith (2019a). Title. J 5:1990-1995.")
    assert primary == 2019 and years == [2019]
    assert find_years("Title J 2018;5:10")[1] == [2018]
    clean = strip_identifiers("Paper 2020 https://doi.org/10.2019/abc2020", "10.2019/abc2020")
    assert "2019" not in clean and "doi.org" not in clean
    assert guess_title('Smith J. "A quoted title for testing." J Test. 2020') == "A quoted title for testing"
    assert guess_title("Smith, J. (2020). An APA style title here. Journal, 5.") == "An APA style title here"
    assert parse_reference(REF).primary_year == 2020
    assert normalize("Café — Ünï") == "cafe uni"


def test_online_and_print_publication_years_accept_either_registered_year():
    m = meta(year=2025, publication_years=[2025, 2026])
    c = check_year("Smith J. 2026. Deep learning for reference checking. Journal of Testing Science.", m)
    assert c.outcome == "match"


def test_one_year_publication_difference_is_review_not_false_mismatch():
    m = meta(year=2025, publication_years=[2025])
    c = check_year("Smith J. 2026. Deep learning for reference checking. Journal of Testing Science.", m)
    assert c.outcome == "unknown"
    assert "online-first" in c.detail


def test_title_fragment_is_not_accepted_as_full_match():
    full = "A comprehensive investigation of machine learning methods for clinical diagnosis and prediction"
    shortened = "A comprehensive investigation of machine learning methods"
    c = check_title(shortened, meta(title=full))
    assert c.outcome == "mismatch"
    assert "coverage" in c.detail.lower()


def test_title_missing_even_one_meaningful_main_title_word_is_not_matched():
    full = "A comprehensive investigation of machine learning methods for clinical diagnosis and prediction"
    shortened = "A comprehensive investigation of machine learning methods for clinical diagnosis"
    c = check_title(shortened, meta(title=full))
    assert c.outcome == "mismatch"
    assert "prediction" in c.detail
