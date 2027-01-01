"""
backend/doi_resolver.py
-----------------------
Asks doi.org (the official DOI proxy) whether a DOI is registered.

We use doi.org's REST API instead of opening the publisher's web page:
    GET https://doi.org/api/handles/{doi}
        responseCode 1   -> the DOI is registered (values hold the target URL)
        responseCode 100 -> DOI does not exist (HTTP 404)
        responseCode 200 -> DOI exists but has no URL value
Why: many publishers block automated visitors (HTTP 403), which would wrongly
make valid DOIs look broken. The handle record is the authoritative answer.

We also ask which registration agency owns the DOI:
    GET https://doi.org/doiRA/{doi}  ->  [{"DOI": "...", "RA": "Crossref"}]
That answer is only extra information; if it fails, nothing else is affected.
"""
from backend import error_reporter, http_client
from backend.cache import lookup_cache
from backend.models import ResolverResult, SRC_DOI_ORG
from config import settings


def _agency(doi: str) -> str:
    key = ("doira", doi.lower())
    cached = lookup_cache.get(key)
    if cached is not None:
        return cached
    res = http_client.get_json(f"{settings.DOI_BASE_URL}/doiRA/{http_client.encode_doi(doi)}")
    if res.outcome != "ok":
        return ""
    data = res.data
    first = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})
    agency = str(first.get("RA") or "") if isinstance(first, dict) else ""
    lookup_cache.set(key, agency)
    return agency


def resolve_doi(doi: str) -> ResolverResult:
    key = ("handle", doi.lower())
    cached = lookup_cache.get(key)
    if cached is not None:
        return cached
    url = f"{settings.DOI_BASE_URL}/api/handles/{http_client.encode_doi(doi)}"
    res = http_client.get_json(url)

    if res.outcome == "ok":
        data = res.data if isinstance(res.data, dict) else {}
        code = data.get("responseCode")
        if code == 1:
            target = ""
            for v in data.get("values") or []:
                if isinstance(v, dict) and v.get("type") == "URL":
                    target = str((v.get("data") or {}).get("value") or "")
                    break
            out = ResolverResult("registered" if target else "no_url", target,
                                 _agency(doi), url=url)
        elif code == 200:
            out = ResolverResult("no_url", "", _agency(doi), url=url,
                                 error_code="DOI_NOT_FOUND",
                                 error_message="The DOI is registered but has no web address attached.")
        elif code == 100:
            out = ResolverResult("not_registered", url=url, error_code="DOI_NOT_FOUND",
                                 error_message="doi.org does not know this DOI.")
        else:
            return ResolverResult("error", url=url, error_code="BAD_RESPONSE",
                                  error_message=f"Unexpected doi.org response code: {code!r}")
    elif res.outcome == "not_found":
        out = ResolverResult("not_registered", url=url, error_code="DOI_NOT_FOUND",
                             error_message="doi.org does not know this DOI.")
    else:
        return ResolverResult("error", url=url,
                              error_code=error_reporter.code_for_outcome(res.outcome),
                              error_message=res.error)
    lookup_cache.set(key, out)      # only definite answers are cached
    return out
