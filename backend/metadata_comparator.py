"""
backend/metadata_comparator.py
------------------------------
Compares the text of a reference with the metadata a registry returned.
Every check returns a FieldCheck with a plain-English `detail`, so the user
can always see WHY something was called a match or a mismatch.

HOW SIMILARITY IS CALCULATED (all scores 0-100, thresholds in config/settings.py)
-------------------------------------------------------------------------------
Text is first "normalised": accents removed, lower-case, punctuation -> spaces.

* Title    : rapidfuzz `partial_ratio(title, reference)` = how well the registry
             title appears INSIDE the reference text (100 = appears exactly).
             If the title has a subtitle ("Main: sub") the main part is also tried.
             >= TITLE_MATCH_THRESHOLD match; below = mismatch ("close" if >= TITLE_CLOSE_THRESHOLD).
* Authors  : family names of the first AUTHORS_TO_CHECK registry authors are
             searched in the reference (exact word, or one close spelling
             >= NAME_FUZZY_THRESHOLD). Match = first author found AND at least
             AUTHOR_MATCH_FRACTION of the checked authors found AND they appear
             in the same order as the registry lists them.
* Year     : the year in brackets (or any year if none) must equal the registry
             year (YEAR_TOLERANCE years allowed).
* Journal  : like the title, or - for abbreviated names such as "J. Chem. Phys." -
             at least JOURNAL_ABBREVIATION_FRACTION of the journal words must be
             found as the start of a word in the reference.
* DOI      : the DOI in the reference must equal the DOI in the record.

Scores are hints, NOT proof that a reference is authentic or fake.
"""
import re
import unicodedata

from rapidfuzz import fuzz

from backend.models import FieldCheck, Metadata
from backend.reference_parser import find_years
from config import settings

_STOPWORDS = {"of", "the", "and", "for", "in", "on", "a", "an", "de", "la", "et"}
_TAGS = re.compile(r"<[^>]+>")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", _TAGS.sub(" ", title or "")).strip()


# ------------------------------------------------------------------ title
def title_coverage(title: str, ref_text: str) -> float:
    """Fraction of meaningful words in the registry's main title present in a reference.

    Unlike fuzzy partial matching, this penalises a truncated reference.  We
    intentionally ignore a subtitle after a colon when the main title is a
    meaningful standalone phrase, because many citation styles omit subtitles.
    """
    clean = _clean_title(title)
    main = normalize(re.split(r"[:?]", clean)[0])
    full = normalize(clean)
    candidate = main if len(main.split()) >= 4 else full
    tokens = [w for w in candidate.split() if w not in _STOPWORDS and len(w) > 2]
    if not tokens:
        return 0.0
    ref_tokens = set(normalize(ref_text).split())
    return sum(1 for word in tokens if word in ref_tokens) / len(tokens)


def title_score(title: str, ref_norm: str) -> float:
    t = normalize(_clean_title(title))
    if not t or not ref_norm:
        return 0.0
    if len(t) < 8:
        return 100.0 if f" {t} " in f" {ref_norm} " else 0.0
    score = fuzz.partial_ratio(t, ref_norm)
    main = normalize(re.split(r"[:?]", _clean_title(title))[0])
    if main and main != t and len(main) >= 20:
        score = max(score, fuzz.partial_ratio(main, ref_norm))
    return float(score)


def check_title(ref_text: str, meta: Metadata) -> FieldCheck:
    ref_norm = normalize(ref_text)
    if not meta.title:
        return FieldCheck("Title", "unknown", None, "", "",
                          f"{meta.source} has no title for this DOI.", meta.source)
    if len(ref_norm) < settings.MIN_REFERENCE_CHARS:
        return FieldCheck("Title", "unknown", None, "", _clean_title(meta.title),
                          "The reference text is too short to compare the title.", meta.source)
    score = title_score(meta.title, ref_norm)
    # partial_ratio alone can incorrectly accept a shortened fragment: if a
    # submitted reference contains only a short portion of a longer registry
    # title, that fragment may score 100. Require adequate coverage of the
    # meaningful title words as well as fuzzy similarity. A 100% keyword
    # coverage rule is deliberately conservative to prevent truncated titles
    # from being labelled as fully matched.
    title_norm = normalize(_clean_title(meta.title))
    main_norm = normalize(re.split(r"[:?]", _clean_title(meta.title))[0])
    candidate = main_norm if len(main_norm.split()) >= 4 else title_norm
    title_tokens = [w for w in candidate.split() if w not in _STOPWORDS and len(w) > 2]
    ref_tokens = set(ref_norm.split())
    covered = sum(1 for w in title_tokens if w in ref_tokens)
    coverage = covered / max(1, len(title_tokens))
    # A partial fuzzy match can score 100 even when the user pasted only the
    # beginning of a title. Never label that as a full match: every meaningful
    # word in the registry's main title must be present. The complete original
    # input is compared (the UI preview may be shortened independently).
    if score >= settings.TITLE_MATCH_THRESHOLD and coverage >= 0.999:
        outcome, detail = "match", (f"The {meta.source} title agrees with your reference "
                                      f"(similarity {score:.0f}/100; key-word coverage {coverage:.0%}).")
    elif score >= settings.TITLE_CLOSE_THRESHOLD or coverage < 0.999:
        outcome = "mismatch"
        missing = [w for w in title_tokens if w not in ref_tokens]
        detail = (f"The title is incomplete or different (similarity {score:.0f}/100; "
                  f"key-word coverage {coverage:.0%})."
                  + (f" Missing title words: {', '.join(missing[:12])}." if missing else "")
                  + " Check the full publication title.")
    else:
        outcome = "mismatch"
        detail = (f"The {meta.source} title was not found in your reference "
                  f"(similarity {score:.0f}/100, needs {settings.TITLE_MATCH_THRESHOLD}; "
                  f"key-word coverage {coverage:.0%}).")
    return FieldCheck("Title", outcome, score, "", _clean_title(meta.title), detail, meta.source)


# ------------------------------------------------------------------ authors
# Words that mark an organisation ("corporate author") rather than a person.
_ORG_WORDS = {"association", "organization", "organisation", "committee", "society", "institute",
              "university", "consortium", "council", "foundation", "agency", "department", "center",
              "centre", "network", "board", "group", "collaboration", "collaborative", "team", "force",
              "commission", "academy", "federation", "initiative", "program", "programme", "bureau",
              "ministry", "laboratory", "college", "hospital", "company", "inc", "ltd", "llc"}
_ORG_SKIP = {"of", "the", "and", "for", "on", "in", "de", "la", "et"}
_ET_AL = re.compile(r"\bet\s+al\b")


def is_organisation(author) -> bool:
    """True for corporate authors: flagged by the registry, or a multi-word name with no given name."""
    if getattr(author, "is_org", False):
        return True
    if author.given:
        return False
    words = normalize(author.family or author.display).split()
    return len(words) >= 2 and any(w in _ORG_WORDS for w in words)


def _acronym(name: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z]+", name) if w.lower() not in _ORG_SKIP]
    return "".join(w[0].upper() for w in words) if len(words) >= 2 else ""


def _find_org(name: str, ref_text: str, ref_norm: str):
    """Position of an organisation name (or its acronym, e.g. ADA) in the reference, else None."""
    n = re.sub(r"^the\s+", "", normalize(name))
    if len(n) >= 6 and fuzz.partial_ratio(n, ref_norm) >= 88:
        idx = ref_norm.find(n)
        return idx if idx >= 0 else 0
    acro = _acronym(name)
    if len(acro) >= 2:
        m = re.search(rf"(?<![A-Za-z]){acro}(?![A-Za-z])", ref_text)
        if m:
            return m.start()
    return None


def _find_name(family: str, ref_norm: str, ref_tokens: list):
    """Return the position of a family name in the reference, or None."""
    fam = normalize(family)
    if not fam:
        return None
    m = re.search(rf"(?<!\w){re.escape(fam)}(?!\w)", ref_norm)
    if m:
        return m.start()
    parts = fam.split()
    if len(parts) > 1 and len(parts[-1]) >= 4:        # "van der Berg" written as "Berg"
        m = re.search(rf"(?<!\w){re.escape(parts[-1])}(?!\w)", ref_norm)
        if m:
            return m.start()
    if len(fam) >= 5:                                   # tolerate a small spelling difference
        best, best_tok = 0, None
        for tok in ref_tokens:
            if abs(len(tok) - len(fam)) <= 2:
                s = fuzz.ratio(fam, tok)
                if s > best:
                    best, best_tok = s, tok
        if best >= settings.NAME_FUZZY_THRESHOLD:
            return ref_norm.find(best_tok)
    return None


def _initials_note(author, pos: int, ref_norm: str) -> str:
    """Compare given-name initials found NEXT TO the family name. Returns '' or a short warning."""
    given = normalize(author.given).split()
    if not given:
        return ""
    initial = given[0][0]
    toks = [(m.group(), m.start(), m.end()) for m in re.finditer(r"\w+", ref_norm)]
    idx = next((i for i, (_, st, en) in enumerate(toks) if st <= pos < en), None)
    if idx is None:
        return ""
    window = [t for t, _, _ in toks[max(0, idx - 3):idx] + toks[idx + 1: idx + 4]]
    if any(w == given[0] for w in window):                 # full first name is written out
        return ""
    initials = [w for w in window if len(w) <= 2]
    if not initials or any(initial in w for w in initials):
        return ""
    return f"initials differ (registry: {initial.upper()}., reference: {'/'.join(i.upper() for i in initials[:2])})"


def reference_has_author_segment(ref_text: str) -> bool:
    """False when the reference seems to start with the year or title, i.e. lists no authors."""
    head = re.split(r"\(\s*(?:1[5-9]|20)\d\d|(?<!\d)(?:1[5-9]|20)\d\d(?!\d)|\.\s", ref_text, maxsplit=1)[0]
    return len(normalize(head)) >= 3


def compare_author_list(ref_text: str, meta: Metadata):
    """
    Returns (items, positions_for_persons, et_al)
    items: one dict per checked registry author: name, kind, status, note, found(bool)
    """
    ref_norm = normalize(ref_text)
    tokens = ref_norm.split()
    et_al = bool(_ET_AL.search(ref_norm))
    items = []
    for a in meta.authors[:settings.AUTHORS_TO_CHECK]:
        org = is_organisation(a)
        if org:
            pos = _find_org(a.display or a.family, ref_text, ref_norm)
            note = "" if pos is None else (
                "" if normalize(a.display or a.family) in ref_norm else "matched by acronym")
        else:
            pos = _find_name(a.family, ref_norm, tokens)
            note = "" if pos is None else _initials_note(a, pos, ref_norm)
        status = "not found" if pos is None else ("found (initials differ)" if note.startswith("initials") else "found")
        items.append({"name": a.display or a.family, "kind": "organisation" if org else "person",
                      "status": status, "note": note, "found": pos is not None,
                      "pos": pos, "person": not org})
    return items, et_al


def first_author_found(ref_text: str, meta: Metadata):
    """True / False / None (None = the record lists no authors)."""
    if not meta.authors:
        return None
    items, _ = compare_author_list(ref_text, meta)
    return items[0]["found"]


def check_authors(ref_text: str, meta: Metadata) -> FieldCheck:
    if not meta.authors:
        return FieldCheck("Authors", "unknown", None, "", "",
                          f"{meta.source} lists no authors for this DOI, so the authors cannot be compared.",
                          meta.source)
    items, et_al = compare_author_list(ref_text, meta)
    shown = [{k: it[k] for k in ("name", "kind", "status", "note")} for it in items]
    retrieved = meta.authors_text(limit=settings.AUTHORS_TO_CHECK)
    summary = ", ".join(f"{it['name']} {'✓' if it['found'] else '✗'}" for it in items)
    n = len(items)
    found_n = sum(it["found"] for it in items)
    score = round(found_n / n * 100, 1)

    # Many standards documents are cited under a corporate/committee author only,
    # even when Crossref also lists individual committee members. Do not call this
    # a mismatch merely because those members are omitted from the citation.
    if items and items[0]["kind"] == "organisation" and items[0]["found"]:
        later_people = [it for it in items[1:] if it["person"]]
        if later_people and not any(it["found"] for it in later_people):
            return FieldCheck(
                "Authors", "match", score, "", retrieved,
                f"The corporate/committee author ({items[0]['name']}) matches. "
                "The reference cites the organisation as the author and does not list individual committee members; "
                f"their omission is not treated as an author mismatch. Checked: {summary}.",
                meta.source, shown)
    notes = [f"{it['name']}: {it['note']}" for it in items if it["note"]]
    note_text = (" Notes: " + "; ".join(notes) + ".") if notes else ""
    all_org = all(it["kind"] == "organisation" for it in items)
    who = "organisation" if all_org else "first author"

    if not items[0]["found"]:
        if not reference_has_author_segment(ref_text):
            return FieldCheck("Authors", "unknown", None, "", retrieved,
                              f"Your reference does not seem to list any authors, so they could not be compared "
                              f"(registry: {retrieved}).", meta.source, shown)
        extra = (" An organisation can be written in full or as its acronym (for example ADA)."
                 if items[0]["kind"] == "organisation" else "")
        return FieldCheck("Authors", "mismatch", score, "", retrieved,
                          f"The {who} in {meta.source} ({items[0]['name']}) was not found in your reference."
                          f"{extra} Checked: {summary}.", meta.source, shown)
    if et_al:
        return FieldCheck("Authors", "match", score, "", retrieved,
                          f"Your reference uses 'et al.'; the first author ({items[0]['name']}) was found. "
                          f"Checked: {summary}.{note_text}", meta.source, shown)
    if found_n / n < settings.AUTHOR_MATCH_FRACTION:
        return FieldCheck("Authors", "mismatch", score, "", retrieved,
                          f"Only {found_n} of the first {n} authors were found. Checked: {summary}.{note_text}",
                          meta.source, shown)
    pos = [it["pos"] for it in items if it["found"] and it["person"]]
    if pos != sorted(pos):
        return FieldCheck("Authors", "mismatch", score, "", retrieved,
                          f"The authors were found but in a different order than in {meta.source}. "
                          f"Checked: {summary}.{note_text}", meta.source, shown)
    return FieldCheck("Authors", "match", score, "", retrieved,
                      f"First {n} author(s) found in the same order. Checked: {summary}.{note_text}",
                      meta.source, shown)


# ------------------------------------------------------------------ year
def check_year(ref_text: str, meta: Metadata) -> FieldCheck:
    if not meta.year:
        return FieldCheck("Year", "unknown", None, "", "",
                          f"{meta.source} has no publication year for this DOI.", meta.source)
    primary, years = find_years(ref_text)
    if not years:
        return FieldCheck("Year", "unknown", None, "", str(meta.year),
                          "No year could be found in your reference.", meta.source)
    shown = ", ".join(str(y) for y in years)
    registry_years = list(dict.fromkeys([y for y in (meta.publication_years or []) if y]))
    if meta.year and meta.year not in registry_years:
        registry_years.insert(0, meta.year)
    if any(abs(y - ry) <= settings.YEAR_TOLERANCE for y in years for ry in registry_years):
        registry_text = "/".join(str(y) for y in registry_years) or str(meta.year)
        return FieldCheck("Year", "match", 100.0, shown, registry_text,
                          f"The reference year matches a publication year recorded by {meta.source}.", meta.source)
    diff = min((abs(y - ry) for y in years for ry in registry_years), default=999)
    registry_text = "/".join(str(y) for y in registry_years) or str(meta.year)
    if diff == 1:
        return FieldCheck("Year", "unknown", None, shown, registry_text,
                          f"Your reference says {shown}, while {meta.source} records {registry_text}. "
                          "A one-year difference can occur between online-first and issue publication dates; "
                          "this is flagged for manual review rather than automatically called a mismatch.", meta.source)
    return FieldCheck("Year", "mismatch", 0.0, shown, registry_text,
                      f"Your reference says {shown}, but {meta.source} records {registry_text}.",
                      meta.source)


# ------------------------------------------------------------------ journal
def _abbreviation_fraction(container_norm: str, ref_tokens: list) -> float:
    words = [w for w in container_norm.split() if w not in _STOPWORDS and len(w) > 1]
    if not words:
        return 0.0
    hits = 0
    for w in words:
        if any(t == w or (len(t) >= 3 and w.startswith(t)) for t in ref_tokens):
            hits += 1
    return hits / len(words)


def check_journal(ref_text: str, meta: Metadata) -> FieldCheck:
    if not meta.container:
        return FieldCheck("Journal", "unknown", None, "", "",
                          f"{meta.source} has no journal / publication name for this DOI.", meta.source)
    ref_norm = normalize(ref_text)
    c = normalize(meta.container)
    if len(c) < 3 or not ref_norm:
        return FieldCheck("Journal", "unknown", None, "", meta.container,
                          "The name is too short to compare.", meta.source)
    score = float(fuzz.partial_ratio(c, ref_norm)) if len(c) >= 8 else (
        100.0 if f" {c} " in f" {ref_norm} " else 0.0)
    if score >= settings.JOURNAL_MATCH_THRESHOLD:
        return FieldCheck("Journal", "match", score, "", meta.container,
                          f"The name '{meta.container}' was found in your reference.", meta.source)
    frac = _abbreviation_fraction(c, ref_norm.split())
    if frac >= settings.JOURNAL_ABBREVIATION_FRACTION:
        return FieldCheck("Journal", "match", round(frac * 100, 1), "", meta.container,
                          f"An abbreviated form of '{meta.container}' was recognised "
                          f"({frac:.0%} of its words found).", meta.source)
    return FieldCheck("Journal", "mismatch", score, "", meta.container,
                      f"'{meta.container}' (from {meta.source}) was not found in your reference "
                      f"(similarity {score:.0f}/100, abbreviation check {frac:.0%}).", meta.source)


# ------------------------------------------------------------------ DOI
def check_doi(ref_doi_normalized: str, meta: Metadata) -> FieldCheck:
    if not meta.doi:
        return FieldCheck("DOI", "unknown", None, ref_doi_normalized, "",
                          f"{meta.source} did not repeat the DOI.", meta.source)
    if meta.doi.lower() == ref_doi_normalized.lower():
        return FieldCheck("DOI", "match", 100.0, ref_doi_normalized, meta.doi.lower(),
                          "The DOI in your reference equals the DOI in the record.", meta.source)
    return FieldCheck("DOI", "mismatch", 0.0, ref_doi_normalized, meta.doi.lower(),
                      f"{meta.source} returned a different DOI ({meta.doi}).", meta.source)


# ------------------------------------------------------------------ all together
def compare_reference(ref_text: str, ref_doi_normalized: str, meta: Metadata) -> list:
    """Run all five checks. `ref_text` should already have the DOI / URLs removed."""
    return [
        check_title(ref_text, meta),
        check_authors(ref_text, meta),
        check_year(ref_text, meta),
        check_journal(ref_text, meta),
        check_doi(ref_doi_normalized, meta),
    ]


def compare_registries(a: Metadata, b: Metadata) -> list:
    """Return a list of differences between two registries' records (empty = agree)."""
    diffs = []
    if a.title and b.title and fuzz.token_sort_ratio(normalize(a.title), normalize(b.title)) < 90:
        diffs.append(f"Titles differ: {a.source}: '{a.title}' vs {b.source}: '{b.title}'.")
    if a.year and b.year and a.year != b.year:
        diffs.append(f"Years differ: {a.source}: {a.year} vs {b.source}: {b.year}.")
    if a.authors and b.authors and normalize(a.authors[0].family) != normalize(b.authors[0].family):
        diffs.append(f"First authors differ: {a.source}: {a.authors[0].family} vs "
                     f"{b.source}: {b.authors[0].family}.")
    return diffs
