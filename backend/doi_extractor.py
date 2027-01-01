"""
backend/doi_extractor.py
------------------------
Finds DOI strings inside a reference.

Supported forms:
    https://doi.org/10.xxxx/xxxxx      http://dx.doi.org/10.xxxx/xxxxx
    doi:10.xxxx/xxxxx                  10.xxxx/xxxxx

A DOI can legally contain characters like ( ) ; < > so we do NOT cut at them.
We only remove punctuation that belongs to the sentence, not to the DOI:
* trailing . , ; : ! ? and quotes
* a trailing closing bracket ) ] } > ONLY when it has no matching opening
  bracket inside the DOI (so "(10.1/abc)" loses ")" but
  "10.1002/(SICI)1097-4571" keeps its brackets).
"""
import re
from dataclasses import dataclass, field
from urllib.parse import unquote

# 10. + 4-9 digit registrant code (optionally .sub-codes) + / + suffix
_STRICT = re.compile(r"(?<!\d)(10\.\d{4,9}(?:\.\d+)*/[^\s]+)")
# A DOI marker followed by something that starts with a digit but is not a proper DOI
_LOOSE = re.compile(r"(?i)(?:\bdoi\b\s*[:=]?\s*|doi\.org/)(\d[^\s]*)")

_TRAILING_PUNCT = ".,;:!?'\"“”‘’"
_CLOSERS = {")": "(", "]": "[", "}": "{", ">": "<"}


def clean_doi(candidate: str) -> str:
    """Remove sentence punctuation around a DOI candidate (see module docstring)."""
    s = candidate
    if re.search(r"%2f", s, re.IGNORECASE):
        s = unquote(s)
    # a straight or curly double quote can never be part of what we want
    s = re.split(r"[\"“”]", s)[0]
    changed = True
    while s and changed:
        changed = False
        if s[-1] in _TRAILING_PUNCT:
            s = s[:-1]
            changed = True
        elif s[-1] in _CLOSERS and s.count(s[-1]) > s.count(_CLOSERS[s[-1]]):
            s = s[:-1]
            changed = True
    return s


@dataclass
class ExtractionResult:
    doi: str = ""                       # first DOI-like string found ("" if none)
    other_dois: list = field(default_factory=list)
    loose: bool = False                 # True = found only after a "doi" marker and not well formed

    @property
    def found(self) -> bool:
        return bool(self.doi)


def extract_doi(text: str) -> ExtractionResult:
    """Find the DOI(s) in one reference."""
    if not text:
        return ExtractionResult()
    found = []
    for m in _STRICT.finditer(text):
        d = clean_doi(m.group(1))
        if d and d.lower() not in [x.lower() for x in found]:
            found.append(d)
    if found:
        return ExtractionResult(doi=found[0], other_dois=found[1:])
    m = _LOOSE.search(text)
    if m:
        d = clean_doi(m.group(1))
        if d:
            return ExtractionResult(doi=d, loose=True)
    return ExtractionResult()
