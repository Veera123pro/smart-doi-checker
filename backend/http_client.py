"""
backend/http_client.py
----------------------
ONE place that talks to the internet. Every registry module uses it, so
timeouts, retries, back-off, rate-limit handling and the "stop hammering a
dead service" safety are written only once.

Outcomes (the `outcome` field of HttpResult):
    ok             HTTP 2xx and valid JSON
    not_found      HTTP 404 (a real answer: "this record does not exist here")
    rate_limited   HTTP 429 even after retries
    timeout        no answer in time, even after retries
    network_error  connection problem, even after retries
    http_error     other HTTP error (5xx after retries, or 4xx)
    bad_response   2xx but the body was not valid JSON

Error messages always say WHICH exception happened and for WHICH host, so a
problem such as a firewall, a proxy or a DNS failure can be recognised.

Circuit breaker (avoids pointless waiting)
------------------------------------------
If one host fails several times in a row with a technical problem (timeout,
connection error, rate limit, server error), further requests to that host are
skipped for a short time instead of each waiting for its own timeout. Skipped
requests are reported as technical failures (never as "invalid DOI").
The breaker is reset at the start of every batch.
"""
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import quote, urlparse

import requests

from config import settings

_TRANSIENT = {"timeout", "network_error", "rate_limited", "http_error"}


@dataclass
class HttpResult:
    outcome: str
    status_code: Optional[int] = None
    data: Any = None
    error: str = ""
    seconds: float = 0.0


# ------------------------------------------------------------------ circuit breaker
_breaker_lock = threading.Lock()
_breaker = {}      # host -> {"fails": int, "open_until": float, "last": HttpResult}


def reset_circuit_breaker() -> None:
    with _breaker_lock:
        _breaker.clear()


def _breaker_skip(host: str) -> Optional[HttpResult]:
    with _breaker_lock:
        st = _breaker.get(host)
        if st and st["open_until"] > time.time():
            last = st["last"]
            return HttpResult(
                last.outcome, last.status_code,
                error=(f"Skipped: {host} failed {st['fails']} times in a row, so further requests "
                       f"were paused for a short time. Last error: {last.error}")[:400])
    return None


def _breaker_record(host: str, result: HttpResult) -> None:
    with _breaker_lock:
        st = _breaker.setdefault(host, {"fails": 0, "open_until": 0.0, "last": result})
        if result.outcome in _TRANSIENT and not (result.outcome == "http_error"
                                                 and (result.status_code or 0) < 500):
            st["fails"] += 1
            st["last"] = result
            if st["fails"] >= settings.CIRCUIT_BREAKER_FAILURES:
                st["open_until"] = time.time() + settings.CIRCUIT_BREAKER_SECONDS
        else:
            st["fails"] = 0
            st["open_until"] = 0.0


# ------------------------------------------------------------------ helpers
def _sleep(seconds: float) -> None:
    """Wait between retries (a separate function so tests can skip the waiting)."""
    time.sleep(seconds)


def encode_doi(doi: str) -> str:
    """Make a DOI safe to put inside a URL path (keeps '/' and brackets readable)."""
    return quote(doi, safe="/()")


def _json_or_none(resp):
    try:
        return resp.json()
    except ValueError:
        return None


def _retry_after_seconds(resp) -> Optional[float]:
    value = resp.headers.get("Retry-After")
    try:
        return min(float(value), settings.MAX_RETRY_AFTER_SECONDS)
    except (TypeError, ValueError):
        return None


def _describe(exc: Exception, host: str) -> str:
    """Readable text for a request exception (type + short message + host)."""
    text = str(exc).replace("\n", " ")
    return f"{type(exc).__name__} while contacting {host}: {text[:230]}"


# ------------------------------------------------------------------ main call
def get_json(url: str, params: Optional[dict] = None, retries: Optional[int] = None,
             use_breaker: bool = True) -> HttpResult:
    host = urlparse(url).netloc
    if use_breaker:
        skipped = _breaker_skip(host)
        if skipped:
            return skipped
    headers = {"User-Agent": settings.user_agent(), "Accept": "application/json"}
    attempts = (settings.MAX_RETRIES if retries is None else retries) + 1
    started = time.perf_counter()
    last = HttpResult("network_error", error="No request was made.")
    for attempt in range(attempts):
        wait = settings.RETRY_BACKOFF_SECONDS * (2 ** attempt)
        try:
            resp = requests.get(url, params=params, headers=headers,
                                timeout=(settings.CONNECT_TIMEOUT, settings.REQUEST_TIMEOUT))
        except requests.Timeout as exc:
            last = HttpResult("timeout", error=f"Request timed out ({_describe(exc, host)})")
        except requests.RequestException as exc:
            last = HttpResult("network_error", error=_describe(exc, host))
        else:
            code = resp.status_code
            if code == 404:
                last = HttpResult("not_found", 404, _json_or_none(resp))
                break
            if 200 <= code < 300:
                data = _json_or_none(resp)
                last = (HttpResult("bad_response", code,
                                   error=f"{host} returned something that is not JSON.")
                        if data is None else HttpResult("ok", code, data))
                break
            if code == 429:
                last = HttpResult("rate_limited", code,
                                  error=f"Too many requests (HTTP 429) from {host}.")
                wait = _retry_after_seconds(resp) or wait
            elif code >= 500:
                last = HttpResult("http_error", code, error=f"Server error (HTTP {code}) from {host}.")
            else:
                last = HttpResult("http_error", code,
                                  error=f"Request refused by {host} (HTTP {code} {resp.reason or ''}).".replace("  ", " "))
                break
        if attempt < attempts - 1:
            _sleep(wait)
    last.seconds = round(time.perf_counter() - started, 2)
    if use_breaker:
        _breaker_record(host, last)
    return last
