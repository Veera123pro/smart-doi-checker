from backend.models import LookupResult, Metadata, VerificationResult
from backend.reference_alerts import apply_reference_alerts, detect_arxiv
from backend.crossref_service import parse_work


def test_detect_arxiv_url():
    found, arxiv_id, url = detect_arxiv("Smith. https://arxiv.org/abs/2401.12345v2")
    assert found and arxiv_id == "2401.12345v2"
    assert url.endswith("/2401.12345v2")


def test_detect_arxiv_doi():
    found, arxiv_id, _ = detect_arxiv("Smith et al.", "10.48550/arXiv.2401.12345")
    assert found and arxiv_id == "2401.12345"


def test_parse_crossref_retraction_relation():
    meta = parse_work({
        "DOI": "10.1234/example",
        "title": ["Example article"],
        "relation": {"is-retracted-by": [{"id-type": "doi", "id": "10.1234/retraction"}]},
    })
    assert meta.is_retracted is True
    assert meta.retraction_doi == "10.1234/retraction"


def test_apply_alerts_to_result():
    result = VerificationResult(index=1, original="arXiv:2401.12345", text="arXiv:2401.12345")
    result.crossref = LookupResult(
        source="Crossref", outcome="found",
        metadata=Metadata(source="Crossref", is_retracted=True,
                          retraction_doi="10.1234/retraction",
                          retraction_notice="Crossref retraction relationship"),
    )
    apply_reference_alerts(result)
    assert result.is_arxiv is True
    assert result.retracted is True
    assert result.retraction_doi == "10.1234/retraction"
