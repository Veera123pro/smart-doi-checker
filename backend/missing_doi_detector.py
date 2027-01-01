"""
backend/missing_doi_detector.py
-------------------------------
For a reference WITHOUT a DOI: search Crossref and DataCite for records that
look like it and describe how similar each one is.

Important rules (from the project specification):
* A candidate is only a SUGGESTION. It is never written into the reference's
  DOI field and never treated as verified.
* Similarity scores are hints, not proof. The user decides.

NOTE ON PRIVACY: the text of a reference WITHOUT a DOI is sent to Crossref and
DataCite as a search query. References that contain a DOI send only the DOI.
"""
from backend import crossref_service, datacite_service
from backend.metadata_comparator import (
    check_year, first_author_found, normalize, title_coverage, title_score,
)
from backend.models import Candidate, Metadata


def build_query(text_without_identifiers: str) -> str:
    return text_without_identifiers


def make_candidate(ref_text: str, meta: Metadata) -> Candidate:
    ref_norm = normalize(ref_text)
    year_check = check_year(ref_text, meta)
    year_match = None if year_check.outcome == "unknown" else year_check.outcome == "match"
    author_points = 20.0 if first_author_found(ref_text, meta) is True else 0.0
    year_points = 10.0 if year_match is True else (5.0 if year_match is None else 0.0)
    # A ranked discovery score, not an originality/plagiarism score. Partial
    # fuzzy title matches are discounted when the pasted reference omits words.
    coverage = title_coverage(meta.title, ref_text)
    fuzzy_title = title_score(meta.title, ref_norm)
    title_points = fuzzy_title * 0.70 * coverage
    match_score = round(title_points + author_points + year_points, 1)
    # A candidate with an incomplete title can never receive High confidence.
    confidence = ("High" if match_score >= 85 and coverage >= 0.999 else
                  "Medium" if match_score >= 65 and coverage >= 0.90 else "Low")
    return Candidate(
        source=meta.source,
        doi=meta.doi,
        title=meta.title,
        authors=meta.authors_text(limit=3),
        year=meta.year,
        container=meta.container,
        title_score=round(title_score(meta.title, ref_norm), 1),
        first_author_found=first_author_found(ref_text, meta),
        year_match=year_match,
        match_score=match_score,
        confidence=confidence,
        metadata=meta,
    )


def candidates_from_results(ref_text: str, search_results: list) -> list:
    """Merge candidates of several SearchResult objects, best title similarity first."""
    seen = set()
    out = []
    for sr in search_results:
        if sr is None or sr.outcome != "ok":
            continue
        for meta in sr.candidates:
            if not meta.doi or meta.doi.lower() in seen:
                continue
            seen.add(meta.doi.lower())
            out.append(make_candidate(ref_text, meta))
    out.sort(key=lambda c: (c.match_score, c.title_score), reverse=True)
    return out


def find_candidates(ref_text: str):
    """Search both registries (sequential helper; the engine runs searches in parallel)."""
    q = build_query(ref_text)
    results = [crossref_service.search_works(q), datacite_service.search_records(q)]
    return candidates_from_results(ref_text, results), results
