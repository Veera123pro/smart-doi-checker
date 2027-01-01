"""
backend/datacite_service.py
---------------------------
Talks to the DataCite REST API (https://api.datacite.org).

Single DOI:  GET /dois/{doi}   -> {"data": {"id":..., "attributes": {...}}}
Search:      GET /dois?query=<text>&page[size]=5

DataCite mostly holds research data, software and some articles. A 404 here
only means "not in DataCite" - it is NOT proof that a DOI is invalid.
"""
import re

from backend import error_reporter, http_client
from backend.cache import lookup_cache
from backend.models import (
    Author, LookupResult, Metadata, SearchResult, SRC_DATACITE,
)
from config import settings


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _publisher(value) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or "")
    return str(value or "")


def parse_record(data: dict) -> Metadata:
    """Convert one DataCite 'data' object into our Metadata (no guessing)."""
    attrs = data.get("attributes") or {}
    authors = []
    for c in attrs.get("creators") or []:
        name = (c.get("name") or "").strip()
        family = (c.get("familyName") or "").strip()
        given = (c.get("givenName") or "").strip()
        is_org = c.get("nameType") == "Organizational"
        if not family:
            if c.get("nameType") == "Personal" and "," in name:
                family = name.split(",")[0].strip()
                given = name.split(",", 1)[1].strip()
            else:
                family = name          # organisation or unknown form: use whole name
        display = name or (f"{family}, {given}" if given else family)
        if display:
            authors.append(Author(family=family, given=given, display=display, is_org=is_org))
    titles = attrs.get("titles") or []
    title = ""
    for t in titles:
        if isinstance(t, dict) and t.get("title"):
            title = str(t["title"])
            break
    container = attrs.get("container") or {}
    types = attrs.get("types") or {}
    pages = ""
    if container.get("firstPage"):
        pages = str(container["firstPage"])
        if container.get("lastPage"):
            pages += f"-{container['lastPage']}"
    return Metadata(
        source=SRC_DATACITE,
        doi=str(attrs.get("doi") or data.get("id") or ""),
        title=title,
        authors=authors,
        year=_to_int(attrs.get("publicationYear")),
        publication_years=([_to_int(attrs.get("publicationYear"))] if _to_int(attrs.get("publicationYear")) else []),
        container=str(container.get("title") or ""),
        volume=str(container.get("volume") or ""),
        issue=str(container.get("issue") or ""),
        pages=pages,
        publisher=_publisher(attrs.get("publisher")),
        work_type=str(types.get("resourceTypeGeneral") or ""),
    )


def _error_lookup(res: http_client.HttpResult, url: str) -> LookupResult:
    return LookupResult(
        source=SRC_DATACITE, outcome="error",
        error_code=error_reporter.code_for_outcome(res.outcome),
        error_message=res.error, http_status=res.status_code, url=url,
    )


def fetch_record(doi: str) -> LookupResult:
    """Look up one DOI in DataCite."""
    key = ("datacite", doi.lower())
    cached = lookup_cache.get(key)
    if cached is not None:
        return cached
    url = f"{settings.DATACITE_BASE_URL}/dois/{http_client.encode_doi(doi)}"
    res = http_client.get_json(url)
    if res.outcome == "ok":
        data = (res.data or {}).get("data")
        if not isinstance(data, dict):
            return _error_lookup(http_client.HttpResult(
                "bad_response", res.status_code, error="Unexpected DataCite response shape."), url)
        out = LookupResult(SRC_DATACITE, "found", parse_record(data),
                           http_status=res.status_code, url=url)
    elif res.outcome == "not_found":
        out = LookupResult(SRC_DATACITE, "not_found", http_status=404, url=url,
                           error_code="DOI_NOT_FOUND",
                           error_message="Not found in DataCite (it may belong to another registry).")
    else:
        return _error_lookup(res, url)
    lookup_cache.set(key, out)
    return out


def search_records(query_text: str) -> SearchResult:
    """Search DataCite for records similar to a free-text reference (missing DOI)."""
    # DataCite's query box understands special syntax (: ( ) " etc.), so we send plain words only.
    words = re.sub(r"[^\w\s]", " ", query_text[:settings.SEARCH_QUERY_MAX_CHARS])
    words = re.sub(r"\s+", " ", words).strip()
    if not words:
        return SearchResult(SRC_DATACITE, "ok", [])
    res = http_client.get_json(f"{settings.DATACITE_BASE_URL}/dois",
                               params={"query": words, "page[size]": settings.SEARCH_RESULTS})
    if res.outcome != "ok":
        return SearchResult(SRC_DATACITE, "error",
                            error_code=error_reporter.code_for_outcome(res.outcome),
                            error_message=res.error or "Search failed.")
    items = (res.data or {}).get("data") or []
    return SearchResult(SRC_DATACITE, "ok", [parse_record(i) for i in items if isinstance(i, dict)])
