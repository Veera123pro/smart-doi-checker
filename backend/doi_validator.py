"""
backend/doi_validator.py
------------------------
Checks DOI *syntax* only (no internet). A DOI that passes here may still not
exist - that is decided later by doi.org and the registries.

Valid syntax:  10.<4 to 9 digits>[.<digits>...]/<suffix without spaces>
"""
import re
from dataclasses import dataclass

DOI_PATTERN = re.compile(r"^10\.\d{4,9}(?:\.\d+)*/\S+$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass
class ValidationResult:
    valid: bool
    normalized: str = ""     # lower-case form (DOIs are case-insensitive)
    reason: str = ""


def validate_doi(doi: str) -> ValidationResult:
    if not doi or not doi.strip():
        return ValidationResult(False, "", "The DOI is empty.")
    d = doi.strip()
    if _CONTROL.search(d):
        return ValidationResult(False, "", "The DOI contains hidden control characters.")
    if re.search(r"\s", d):
        return ValidationResult(False, "", "A DOI cannot contain spaces.")
    if not d.startswith("10."):
        return ValidationResult(False, "", "A DOI must start with '10.'.")
    if "/" not in d:
        return ValidationResult(False, "", "A DOI needs a '/' between the prefix and the suffix.")
    if not DOI_PATTERN.match(d):
        return ValidationResult(
            False, "",
            "The prefix must be '10.' followed by 4 to 9 digits, then '/' and a suffix.",
        )
    return ValidationResult(True, d.lower(), "")
