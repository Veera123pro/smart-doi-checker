"""
backend/input_processor.py
--------------------------
Turns the big pasted text into a list of separate references.

Rules:
* If the text contains blank lines, references are the blocks between blank
  lines (a long reference may wrap over several lines).
* Otherwise every non-empty line is one reference.
* The ORIGINAL text of each reference is kept exactly as pasted (only leading
  and trailing spaces are trimmed). A cleaned copy is made for matching.
"""
import re

from backend.models import Reference
from config import settings


class InputError(ValueError):
    """Raised when the pasted text cannot be accepted. The message is user-friendly."""


_NUMBERING = re.compile(r"^\s*(?:\[\d{1,3}\]|\(\d{1,3}\)|\d{1,3}[.)])\s+")


def split_references(raw: str) -> list:
    """Split raw pasted text into reference strings (originals)."""
    if not raw or not raw.strip():
        return []
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    if re.search(r"\n[ \t]*\n", raw):
        blocks = re.split(r"\n[ \t]*\n", raw)
    else:
        blocks = raw.split("\n")
    return [b.strip() for b in blocks if b.strip()]


def clean_for_matching(original: str) -> str:
    """One-line copy of a reference without list numbering like '[1]' or '3.'."""
    text = re.sub(r"\s+", " ", original.replace("\n", " ")).strip()
    return _NUMBERING.sub("", text, count=1).strip()


def count_references(raw: str) -> int:
    return len(split_references(raw))


def parse_input(raw: str) -> list:
    """Return a list[Reference] or raise InputError with a clear message."""
    if raw is None or not raw.strip():
        raise InputError("Please paste at least one reference. The box is empty.")
    if len(raw) > settings.MAX_INPUT_CHARS:
        raise InputError(
            f"The pasted text is too long ({len(raw):,} characters). "
            f"The limit is {settings.MAX_INPUT_CHARS:,} characters."
        )
    parts = split_references(raw)
    if not parts:
        raise InputError("No references were found in the text.")
    if len(parts) > settings.MAX_REFERENCES:
        raise InputError(
            f"{len(parts)} references were detected, but the limit is "
            f"{settings.MAX_REFERENCES} per batch. Please remove "
            f"{len(parts) - settings.MAX_REFERENCES} and try again."
        )
    return [Reference(index=i, original=p, text=clean_for_matching(p))
            for i, p in enumerate(parts, start=1)]
