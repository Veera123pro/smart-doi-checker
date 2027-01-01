from backend.missing_doi_detector import make_candidate
from backend.models import Author, Metadata


def test_missing_doi_candidate_is_ranked_but_remains_a_suggestion():
    metadata = Metadata(
        source="Crossref",
        doi="10.1234/example",
        title="A study of diabetes and glucose regulation",
        authors=[Author(family="Smith", display="Smith")],
        year=2020,
        container="Example Journal",
    )
    candidate = make_candidate(
        "Smith J. A study of diabetes and glucose regulation. Example Journal. 2020.",
        metadata,
    )
    assert candidate.doi == "10.1234/example"
    assert candidate.match_score == 100.0
    assert candidate.confidence == "High"
    assert "not verified" in candidate.note.lower()


def test_truncated_missing_doi_reference_does_not_get_high_confidence():
    metadata = Metadata(
        source="Crossref", doi="10.1234/example",
        title="A study of diabetes and glucose regulation in adults",
        authors=[Author(family="Smith", display="Smith")],
        year=2020, container="Example Journal",
    )
    candidate = make_candidate(
        "Smith J. A study of diabetes and glucose regulation. Example Journal. 2020.",
        metadata,
    )
    assert candidate.confidence != "High"
