"""
backend/reference_parser.py
---------------------------
Best-effort reading of a free-text reference. References come in many styles
(APA, IEEE, Vancouver ...), so this module only makes SIMPLE, explainable
guesses and never claims certainty.

What it provides:
* strip_identifiers - the reference text without the DOI / URLs (so digits
                      inside a DOI are not mistaken for a year)
* find_years        - the publication year(s) written in the reference
* guess_title       - a best-guess title (shown for information only)
"""
import re
from dataclasses import dataclass, field
from datetime import date

_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_DOI_MARKER = re.compile(r"(?i)\bdoi\b\s*[:=]?")
_YEAR_PAREN = re.compile(r"\(\s*((?:1[5-9]|20)\d\d)[a-z]?\s*\)")
_YEAR_ANY = re.compile(r"(?<![\d.])((?:1[5-9]|20)\d\d)(?![\d])")
_RANGE = re.compile(r"\b\d{3,4}\s*[-–—]\s*\d{3,4}\b")


@dataclass
class ParsedReference:
    clean_text: str = ""
    years: list = field(default_factory=list)
    primary_year: int = 0
    title_guess: str = ""


def strip_identifiers(text: str, doi: str = "") -> str:
    """Remove the DOI, URLs and 'doi:' markers from the text."""
    out = text or ""
    if doi:
        out = re.sub(re.escape(doi), " ", out, flags=re.IGNORECASE)
    out = _URL.sub(" ", out)
    out = _DOI_MARKER.sub(" ", out)
    return re.sub(r"\s+", " ", out).strip()


def find_years(text: str):
    """Return (primary_year, all_years). Years in brackets like (2019) win."""
    max_year = date.today().year + 1
    ok = lambda y: 1500 <= y <= max_year
    paren = [int(m.group(1)) for m in _YEAR_PAREN.finditer(text) if ok(int(m.group(1)))]
    no_ranges = _RANGE.sub(" ", text)          # page ranges like 1990-1995 are not years
    anyy = [int(m.group(1)) for m in _YEAR_ANY.finditer(no_ranges) if ok(int(m.group(1)))]
    primary = paren[0] if paren else 0
    years = paren if paren else anyy
    return primary, years


def guess_title(text: str) -> str:
    """Very simple heuristics: quoted text, APA position, else the longest sentence."""
    m = re.search(r"[\"“”](.{10,}?)[\"“”]", text)
    if m:
        return m.group(1).strip(" ,.")
    m = re.search(r"\(\s*(?:1[5-9]|20)\d\d[a-z]?\s*\)\.?\s*(.+?)(?:\.\s|\?\s|$)", text)
    if m and len(m.group(1).split()) >= 3:
        return m.group(1).strip()
    segments = [s.strip() for s in re.split(r"\.\s+", text) if s.strip()]
    candidates = [s for s in segments[1:] if not _YEAR_ANY.search(s)]
    if candidates:
        return max(candidates, key=len)
    return ""


def parse_reference(text: str, doi: str = "") -> ParsedReference:
    clean = strip_identifiers(text, doi)
    primary, years = find_years(clean)
    return ParsedReference(clean_text=clean, years=years, primary_year=primary,
                           title_guess=guess_title(clean))
