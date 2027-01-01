"""Conservative alerts for arXiv preprints and Crossref retraction relationships."""
import re

_ARXIV_PATTERNS = (
    re.compile(r"https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/([^?#\s]+)", re.I),
    re.compile(r"\b(?:arXiv\s*:\s*)([a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?|\d{4}\.\d{4,5}(?:v\d+)?)", re.I),
)
_ARXIV_DOI = re.compile(r"10\.48550/arxiv\.([a-z-]+(?:\.[a-z]{2})?/\d{7}(?:v\d+)?|\d{4}\.\d{4,5}(?:v\d+)?)", re.I)


def detect_arxiv(reference: str, doi: str = ""):
    text = reference or ""
    match = _ARXIV_DOI.search(doi or "") or _ARXIV_DOI.search(text)
    if match:
        arxiv_id = match.group(1)
        return True, arxiv_id, "https://arxiv.org/abs/" + arxiv_id
    for pattern in _ARXIV_PATTERNS:
        match = pattern.search(text)
        if match:
            arxiv_id = match.group(1).rstrip(".,;)")
            return True, arxiv_id, "https://arxiv.org/abs/" + arxiv_id
    return False, "", ""


def apply_reference_alerts(result):
    result.is_arxiv, result.arxiv_id, result.arxiv_url = detect_arxiv(
        result.original, result.doi or result.doi_normalized
    )
    if result.is_arxiv and "arXiv preprint" not in result.flags:
        result.flags.append("arXiv preprint")
    lookups = (result.crossref, result.datacite)
    for lookup in lookups:
        metadata = getattr(lookup, "metadata", None) if lookup and lookup.outcome == "found" else None
        if metadata and getattr(metadata, "is_retracted", False):
            result.retracted = True
            result.retraction_doi = getattr(metadata, "retraction_doi", "") or ""
            result.retraction_notice = getattr(metadata, "retraction_notice", "") or (
                "Crossref records this work as retracted."
            )
            if "Retracted reference" not in result.flags:
                result.flags.append("Retracted reference")
            break
