"""
backend/crossref_service.py
---------------------------
Talks to the Crossref REST API (https://api.crossref.org).

Single DOI:   GET /works/{doi}               -> {"status":"ok","message":{...}}
Search:       GET /works?query.bibliographic=<text>&rows=5

Crossref returns 404 for a DOI that is not in Crossref (it may belong to
DataCite or another agency). That is reported as "not_found", never as "invalid".
Adding a `mailto` parameter puts requests in Crossref's "polite pool".
"""
from backend import error_reporter, http_client
from backend.cache import lookup_cache
from backend.models import (
    Author, LookupResult, Metadata, SearchResult, SRC_CROSSREF,
)
from config import settings

_SELECT = ("DOI,title,author,issued,published-print,published-online,published,"
           "container-title,volume,issue,page,publisher,type,relation,update-to")


def _params(extra: dict = None) -> dict:
    p = dict(extra or {})
    email = settings.contact_email()
    if email:
        p["mailto"] = email
    return p


def _years_from(message: dict) -> list:
    """Return every distinct year Crossref supplies for online/print/issued dates."""
    years = []
    # Online/print dates matter: the journal issue year can differ from online-first.
    for key in ("published-online", "published-print", "issued", "published", "created"):
        parts = (message.get(key) or {}).get("date-parts") or []
        for part in parts:
            if part and part[0]:
                try:
                    year = int(part[0])
                    if 1500 <= year <= 2200 and year not in years:
                        years.append(year)
                except (TypeError, ValueError):
                    continue
    return years


def _year_from(message: dict):
    years = _years_from(message)
    return years[0] if years else None


def _first(value) -> str:
    if isinstance(value, list):
        return str(value[0]) if value else ""
    return str(value) if value else ""


def parse_work(message: dict) -> Metadata:
    """Convert one Crossref 'message' object into our Metadata (no guessing)."""
    authors = []
    for a in message.get("author") or []:
        family = (a.get("family") or "").strip()
        given = (a.get("given") or "").strip()
        name = (a.get("name") or "").strip()      # organisations use "name"
        is_org = False
        if family:
            display = f"{family}, {given}" if given else family
        else:
            display = name               # organisations come as {"name": "..."} without family name
            family = name
            is_org = bool(name)
        if display:
            authors.append(Author(family=family, given=given, display=display, is_org=is_org))
    relation = message.get("relation") or {}
    retraction_items = relation.get("is-retracted-by") or []
    retraction_items = [x for x in retraction_items if isinstance(x, dict)]
    retraction_doi = str((retraction_items[0] or {}).get("id") or "") if retraction_items else ""
    # Some Crossref records expose the retraction as an update relation.
    updates = message.get("update-to") or []
    update_retractions = [x for x in updates if isinstance(x, dict)
                          and str(x.get("type") or "").lower() == "retraction"]
    if update_retractions and not retraction_doi:
        retraction_doi = str(update_retractions[0].get("DOI") or "")
    return Metadata(
        source=SRC_CROSSREF,
        doi=str(message.get("DOI") or ""),
        title=_first(message.get("title")),
        authors=authors,
        year=_year_from(message),
        publication_years=_years_from(message),
        container=_first(message.get("container-title")),
        volume=str(message.get("volume") or ""),
        issue=str(message.get("issue") or ""),
        pages=str(message.get("page") or ""),
        publisher=str(message.get("publisher") or ""),
        work_type=str(message.get("type") or ""),
        is_retracted=bool(retraction_items or update_retractions),
        retraction_doi=retraction_doi,
        retraction_notice=("Crossref records a retraction relationship for this work."
                           if (retraction_items or update_retractions) else ""),
    )


def _error_lookup(res: http_client.HttpResult, url: str) -> LookupResult:
    return LookupResult(
        source=SRC_CROSSREF, outcome="error",
        error_code=error_reporter.code_for_outcome(res.outcome),
        error_message=res.error, http_status=res.status_code, url=url,
    )


def fetch_work(doi: str) -> LookupResult:
    """Look up one DOI in Crossref."""
    key = ("crossref", doi.lower())
    cached = lookup_cache.get(key)
    if cached is not None:
        return cached
    url = f"{settings.CROSSREF_BASE_URL}/works/{http_client.encode_doi(doi)}"
    res = http_client.get_json(url, params=_params() or None)
    if res.outcome == "ok":
        message = (res.data or {}).get("message")
        if not isinstance(message, dict):
            return _error_lookup(http_client.HttpResult(
                "bad_response", res.status_code, error="Unexpected Crossref response shape."), url)
        out = LookupResult(SRC_CROSSREF, "found", parse_work(message),
                           http_status=res.status_code, url=url)
    elif res.outcome == "not_found":
        out = LookupResult(SRC_CROSSREF, "not_found", http_status=404, url=url,
                           error_code="DOI_NOT_FOUND",
                           error_message="Not found in Crossref (it may belong to another registry).")
    else:
        return _error_lookup(res, url)          # errors are never cached
    lookup_cache.set(key, out)
    return out


def search_works(query_text: str) -> SearchResult:
    """Search Crossref for works similar to a free-text reference (missing DOI)."""
    query = query_text[:settings.SEARCH_QUERY_MAX_CHARS]
    url = f"{settings.CROSSREF_BASE_URL}/works"
    res = http_client.get_json(url, params=_params({
        "query.bibliographic": query, "rows": settings.SEARCH_RESULTS, "select": _SELECT}))
    if res.outcome != "ok":
        return SearchResult(SRC_CROSSREF, "error",
                            error_code=error_reporter.code_for_outcome(res.outcome),
                            error_message=res.error or "Search failed.")
    items = ((res.data or {}).get("message") or {}).get("items") or []
    return SearchResult(SRC_CROSSREF, "ok", [parse_work(i) for i in items if isinstance(i, dict)])
