"""
backend/models.py
-----------------
Shared "data shapes" used by every other module. Keeping them in one place
means all modules agree on what a reference, a lookup result or a final
verification result looks like.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# ----------------------------------------------------------------- statuses
STATUS_MATCHED = "Valid and Matched"
STATUS_MISMATCH = "Valid with Mismatch"
STATUS_NOT_FOUND = "Not Found"
STATUS_UNRESOLVED = "Unresolved"
STATUS_TECH_FAIL = "Unverifiable – Technical Failure"
STATUS_PARTIAL = "Partial Metadata"
STATUS_MISSING_DOI = "Missing DOI"
STATUS_DUPLICATE = "Duplicate"

ALL_STATUSES = [
    STATUS_MATCHED, STATUS_MISMATCH, STATUS_NOT_FOUND, STATUS_UNRESOLVED,
    STATUS_TECH_FAIL, STATUS_PARTIAL, STATUS_MISSING_DOI, STATUS_DUPLICATE,
]

# ----------------------------------------------------------------- sources
SRC_CROSSREF = "Crossref"
SRC_DATACITE = "DataCite"
SRC_DOI_ORG = "doi.org"


@dataclass
class Reference:
    """One reference as pasted by the user."""
    index: int          # 1-based number shown to the user
    original: str       # EXACT text pasted (never modified)
    text: str           # cleaned copy used for matching (numbering removed, one line)


@dataclass
class Author:
    family: str = ""
    given: str = ""
    display: str = ""
    is_org: bool = False      # True for organisations / corporate authors ("American Diabetes Association")


@dataclass
class Metadata:
    """Bibliographic data returned by ONE registry (never mixed or invented)."""
    source: str
    doi: str = ""
    title: str = ""
    authors: list = field(default_factory=list)   # list[Author]
    year: Optional[int] = None
    # All registry-supplied publication years (e.g. online-first and print year).
    # Keep the primary year for backward compatibility with existing exports/tests.
    publication_years: list = field(default_factory=list)
    container: str = ""      # journal / book / repository name
    volume: str = ""
    issue: str = ""
    pages: str = ""
    publisher: str = ""
    work_type: str = ""
    # Crossref relationship metadata; True only when the cited work is explicitly marked retracted.
    is_retracted: bool = False
    retraction_doi: str = ""
    retraction_notice: str = ""

    def authors_text(self, limit: Optional[int] = None) -> str:
        names = [a.display or a.family for a in self.authors]
        if limit is not None and len(names) > limit:
            return "; ".join(names[:limit]) + f"; … (+{len(names) - limit} more)"
        return "; ".join(names)

    def missing_core_fields(self) -> list:
        missing = []
        if not self.title:
            missing.append("title")
        if not self.authors:
            missing.append("authors")
        if not self.year:
            missing.append("year")
        return missing


@dataclass
class LookupResult:
    """Outcome of asking one registry about one DOI."""
    source: str
    outcome: str                       # "found" | "not_found" | "error"
    metadata: Optional[Metadata] = None
    error_code: str = ""
    error_message: str = ""
    http_status: Optional[int] = None
    url: str = ""


@dataclass
class SearchResult:
    """Outcome of searching a registry for possible matches (missing DOI)."""
    source: str
    outcome: str                       # "ok" | "error"
    candidates: list = field(default_factory=list)   # list[Metadata]
    error_code: str = ""
    error_message: str = ""


@dataclass
class ResolverResult:
    """Outcome of asking doi.org whether a DOI is registered."""
    outcome: str = "not_checked"       # registered | not_registered | no_url | error | not_checked
    target_url: str = ""
    agency: str = ""                   # e.g. Crossref, DataCite, mEDRA ...
    error_code: str = ""
    error_message: str = ""
    url: str = ""


@dataclass
class FieldCheck:
    """One transparent comparison (title, authors, year, journal or DOI)."""
    field: str
    outcome: str                       # "match" | "mismatch" | "unknown"
    score: Optional[float] = None
    reference_value: str = ""
    retrieved_value: str = ""
    detail: str = ""
    source: str = ""
    items: list = field(default_factory=list)   # per-item results (used by the author check)


@dataclass
class Candidate:
    """A SUGGESTED match for a reference without DOI. Never auto-assigned."""
    source: str
    doi: str
    title: str
    authors: str
    year: Optional[int]
    container: str
    title_score: float
    first_author_found: Optional[bool]
    year_match: Optional[bool]
    match_score: float = 0.0
    confidence: str = "Low"
    note: str = "Suggested match – not verified. Please check it yourself."
    metadata: Optional[Metadata] = None  # exact registry metadata used to build this suggestion


@dataclass
class VerificationResult:
    index: int
    original: str
    text: str
    doi: str = ""
    doi_normalized: str = ""
    other_dois: list = field(default_factory=list)
    syntax_valid: Optional[bool] = None
    status: str = ""
    base_status: str = ""              # status before the "Duplicate" label is applied
    explanation: str = ""
    flags: list = field(default_factory=list)
    errors: list = field(default_factory=list)       # list[dict]
    resolver: Optional[ResolverResult] = None
    crossref: Optional[LookupResult] = None
    datacite: Optional[LookupResult] = None
    checks: dict = field(default_factory=dict)       # source -> list[FieldCheck]
    primary_source: str = ""
    registry_notes: list = field(default_factory=list)
    candidates: list = field(default_factory=list)   # list[Candidate]
    search_errors: list = field(default_factory=list)
    duplicate_of: Optional[int] = None
    duplicate_reasons: list = field(default_factory=list)
    related_refs: list = field(default_factory=list)
    title_guess: str = ""
    years_found: list = field(default_factory=list)
    is_arxiv: bool = False
    arxiv_id: str = ""
    arxiv_url: str = ""
    retracted: bool = False
    retraction_doi: str = ""
    retraction_notice: str = ""


@dataclass
class BatchResult:
    results: list
    summary: dict
    duration_seconds: float = 0.0
