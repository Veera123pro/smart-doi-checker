"""Discover publication candidates using Crossref and DataCite.

Registry discovery is not Google Scholar verification. A user must manually
confirm the exact Scholar record before a candidate is placed in the verified list.
"""
from urllib.parse import quote

from backend import http_client
from backend.crossref_service import parse_work
from backend.datacite_service import parse_record
from config import settings


def _crossref_search(query: str, limit: int):
    params = {
        "query.title": query[:settings.SEARCH_QUERY_MAX_CHARS],
        "rows": limit,
        "select": "DOI,title,author,issued,published-print,published-online,published,container-title,volume,issue,page,publisher,type",
        "sort": "relevance",
        "order": "desc",
    }
    email = settings.contact_email()
    if email:
        params["mailto"] = email
    result = http_client.get_json(f"{settings.CROSSREF_BASE_URL}/works", params=params)
    if result.outcome != "ok":
        return [], result.error or result.outcome
    items = ((result.data or {}).get("message") or {}).get("items") or []
    return [parse_work(item) for item in items if isinstance(item, dict)], ""


def _datacite_search(query: str, limit: int):
    params = {"query": query[:settings.SEARCH_QUERY_MAX_CHARS], "page[size]": limit}
    result = http_client.get_json(f"{settings.DATACITE_BASE_URL}/dois", params=params)
    if result.outcome != "ok":
        return [], result.error or result.outcome
    items = (result.data or {}).get("data") or []
    return [parse_record(item) for item in items if isinstance(item, dict)], ""


def _year_values(meta) -> set[int]:
    values = set()
    for value in (getattr(meta, "publication_years", None) or []) + [getattr(meta, "year", None)]:
        try:
            if value:
                values.add(int(value))
        except (TypeError, ValueError):
            pass
    return values


def _year_matches(meta, year_mode="Any year", year_from=None, year_to=None) -> bool:
    if year_mode == "Any year":
        return True
    years = _year_values(meta)
    if not years:
        return False
    if year_mode == "Exact year":
        return year_from in years
    if year_mode == "Before year":
        return any(y < year_from for y in years)
    if year_mode == "After year":
        return any(y > year_from for y in years)
    if year_mode == "Between years":
        return any(year_from <= y <= year_to for y in years)
    return True


def search_publications(query: str, limit: int = 20, year_mode: str = "Any year",
                        year_from: int | None = None, year_to: int | None = None) -> dict:
    """Return complete DOI-bearing records, deduplicated and optionally year-filtered."""
    query = " ".join((query or "").split())
    limit = max(1, min(int(limit), 20))
    if len(query) < 3:
        return {"items": [], "errors": ["Enter at least 3 characters for the title or topic."], "query": query}
    if year_mode != "Any year" and year_from is None:
        return {"items": [], "errors": ["Choose a valid year for the selected year filter."], "query": query}
    if year_mode == "Between years" and (year_to is None or year_to < year_from):
        return {"items": [], "errors": ["The end year must be greater than or equal to the start year."], "query": query}

    # Fetch a wider candidate pool so year filtering does not unnecessarily return too few hits.
    fetch_limit = min(100, max(limit * 5, 30))
    crossref_items, crossref_error = _crossref_search(query, fetch_limit)
    datacite_items, datacite_error = _datacite_search(query, fetch_limit)

    merged, seen_dois, seen_titles = [], set(), set()
    for source_items in (crossref_items, datacite_items):
        for meta in source_items:
            title_key = " ".join((meta.title or "").casefold().split())
            doi_key = (meta.doi or "").casefold().strip()
            # Exclude incomplete records: do not fabricate authors/year/title or DOI.
            if not (meta.title and meta.authors and meta.year and doi_key):
                continue
            if not _year_matches(meta, year_mode, year_from, year_to):
                continue
            if doi_key in seen_dois or title_key in seen_titles:
                continue
            seen_dois.add(doi_key)
            seen_titles.add(title_key)
            merged.append(meta)
            if len(merged) >= limit:
                break
        if len(merged) >= limit:
            break

    errors = []
    if crossref_error:
        errors.append(f"Crossref: {crossref_error}")
    if datacite_error:
        errors.append(f"DataCite: {datacite_error}")
    return {"items": merged, "errors": errors, "query": query,
            "year_filter": {"mode": year_mode, "from": year_from, "to": year_to}}


def doi_url(doi: str) -> str:
    return f"https://doi.org/{quote(doi.strip(), safe='/()')}" if doi else ""
