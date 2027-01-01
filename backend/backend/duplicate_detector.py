"""
backend/duplicate_detector.py
-----------------------------
Finds repeated references. Three kinds:
  1. same DOI (case-insensitive)
  2. identical text after removing punctuation, case and numbering
  3. near-identical text (minor formatting differences), similarity >= DUPLICATE_NEAR_THRESHOLD

Two references that BOTH have valid but DIFFERENT DOIs are never called
near-duplicates (they are different papers even if the text looks alike).

Result: groups of reference numbers. The FIRST reference of a group is the
"original"; later ones are the duplicates.
"""
import re

from rapidfuzz import fuzz

from backend.metadata_comparator import normalize
from config import settings


def _norm_text(text: str) -> str:
    text = re.sub(r"^\s*(?:\[\d{1,3}\]|\(\d{1,3}\)|\d{1,3}[.)])\s+", "", text or "")
    return normalize(text)


def find_duplicates(items: list) -> dict:
    """
    items: list of dicts {"index": int, "text": str, "doi": str (normalised, may be "")}
    returns: {index: {"duplicate_of": first_index or None, "related": [other indexes],
                      "reasons": [str, ...]}}
    """
    info = {it["index"]: {"duplicate_of": None, "related": [], "reasons": []} for it in items}
    parent = {it["index"]: it["index"] for it in items}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    pair_reasons = {}

    def note(a, b, reason):
        pair_reasons.setdefault((a, b), []).append(reason)
        union(a, b)

    norm = {it["index"]: _norm_text(it["text"]) for it in items}
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            ia, ib = a["index"], b["index"]
            if a["doi"] and b["doi"]:
                if a["doi"] == b["doi"]:
                    note(ia, ib, "same DOI")
                    if norm[ia] == norm[ib]:
                        pair_reasons[(ia, ib)].append("identical text")
                continue   # both have DOIs and they differ -> different papers
            if norm[ia] and norm[ia] == norm[ib]:
                note(ia, ib, "identical text")
            elif norm[ia] and norm[ib] and fuzz.ratio(norm[ia], norm[ib]) >= settings.DUPLICATE_NEAR_THRESHOLD:
                note(ia, ib, "very similar text (minor format differences)")

    groups = {}
    for it in items:
        groups.setdefault(find(it["index"]), []).append(it["index"])
    for root, members in groups.items():
        if len(members) < 2:
            continue
        members.sort()
        first = members[0]
        for m in members:
            info[m]["related"] = [x for x in members if x != m]
            if m != first:
                info[m]["duplicate_of"] = first
        for (a, b), reasons in pair_reasons.items():
            if a in members:
                for tgt in (a, b):
                    for r in reasons:
                        text = f"{r} (refs {a} and {b})"
                        if text not in info[tgt]["reasons"]:
                            info[tgt]["reasons"].append(text)
    return info
