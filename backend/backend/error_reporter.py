"""
backend/error_reporter.py
-------------------------
Plain-English messages for every error code and every status.
"""
from backend.models import (
    STATUS_MATCHED, STATUS_MISMATCH, STATUS_NOT_FOUND, STATUS_UNRESOLVED,
    STATUS_TECH_FAIL, STATUS_PARTIAL, STATUS_MISSING_DOI, STATUS_DUPLICATE,
)

ERROR_MESSAGES = {
    "INVALID_DOI_FORMAT": "The DOI is not written in a valid format, so no lookup was made.",
    "DOI_NOT_FOUND": "This DOI was not found.",
    "API_TIMEOUT": "The service took too long to answer (timeout). This is a technical problem, not proof that the DOI is wrong.",
    "API_RATE_LIMIT": "The service asked us to slow down (rate limit). This is not proof that the DOI is wrong. Please try again in a minute.",
    "NETWORK_FAILURE": "A network problem stopped the check. This is not proof that the DOI is wrong.",
    "HTTP_ERROR": "The service returned an error. This is not proof that the DOI is wrong.",
    "BAD_RESPONSE": "The service sent an answer that could not be read.",
    "INCOMPLETE_METADATA": "The registry record is missing some information (for example the title, authors or year), so it cannot be fully compared.",
    "REGISTRY_DISAGREEMENT": "Crossref and DataCite returned different information for this DOI.",
    "INTERNAL_ERROR": "An unexpected problem happened while checking this reference.",
}

_OUTCOME_TO_CODE = {
    "timeout": "API_TIMEOUT",
    "rate_limited": "API_RATE_LIMIT",
    "network_error": "NETWORK_FAILURE",
    "http_error": "HTTP_ERROR",
    "bad_response": "BAD_RESPONSE",
}


def code_for_outcome(outcome: str) -> str:
    return _OUTCOME_TO_CODE.get(outcome, "HTTP_ERROR")


def make_error(code: str, source: str = "", detail: str = "") -> dict:
    return {
        "code": code,
        "source": source,
        "message": ERROR_MESSAGES.get(code, "An unknown problem happened."),
        "detail": detail,
    }


STATUS_EXPLANATIONS = {
    STATUS_MATCHED: "The DOI exists and the registry record agrees with your reference (title, authors and year).",
    STATUS_MISMATCH: "The DOI exists, but at least one part of your reference (title, authors, year, journal) does not agree with the registry record.",
    STATUS_NOT_FOUND: "No record was found for this DOI, or the DOI is not written in a valid format.",
    STATUS_UNRESOLVED: "The DOI could not be resolved to a web address by doi.org, or doi.org and the registry disagree about it.",
    STATUS_TECH_FAIL: "A technical problem (timeout, rate limit, network error) stopped the check. Nothing can be said about the DOI. Try again later.",
    STATUS_PARTIAL: "The DOI exists, but the available information is incomplete, so the reference could only be partly compared.",
    STATUS_MISSING_DOI: "Your reference has no DOI. Possible matches may be listed for you to review. They are suggestions only.",
    STATUS_DUPLICATE: "This reference repeats an earlier reference (same DOI or same / very similar text).",
}
