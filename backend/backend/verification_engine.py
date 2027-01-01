"""
backend/verification_engine.py
------------------------------
The "brain". It runs the 11 verification steps for a batch of references:

  1 keep original        2 extract DOI        3 check DOI syntax
  4 query Crossref       5 query DataCite     6 check DOI resolution (doi.org)
  7 retrieve metadata    8 compare            9 duplicates
 10 assign status       11 explanation

The work is done in PHASES across the whole batch so lookups can run in a few
parallel threads, but every reference is still judged INDEPENDENTLY: a problem
with one reference can never break another.

Status rules (short version)
----------------------------
* no DOI                                         -> Missing DOI (+ suggestions)
* invalid DOI syntax                             -> Not Found (error INVALID_DOI_FORMAT)
* a registry has the record:
      doi.org says "not registered"              -> Unresolved
      any compared field differs                 -> Valid with Mismatch
      something could not be compared / is empty -> Partial Metadata
      everything agrees                          -> Valid and Matched
* no registry has the record:
      any lookup failed technically              -> Unverifiable – Technical Failure
      doi.org says "not registered"              -> Not Found
      doi.org says registered (other registry)   -> Partial Metadata
      doi.org says registered, no web address    -> Unresolved
      doi.org check also failed                  -> Unverifiable – Technical Failure
* later copies of a repeated reference           -> Duplicate (original status kept in base_status)

A technical failure is NEVER turned into "invalid", and "not found in one
registry" is NEVER enough to call a DOI invalid.
"""
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from backend import (
    crossref_service, datacite_service, doi_resolver, error_reporter,
    http_client, missing_doi_detector,
)
from backend.doi_extractor import extract_doi
from backend.doi_validator import validate_doi
from backend.reference_alerts import apply_reference_alerts
from backend.duplicate_detector import find_duplicates
from backend.input_processor import parse_input
from backend.metadata_comparator import compare_reference, compare_registries
from backend.models import (
    BatchResult, LookupResult, ResolverResult, SearchResult, VerificationResult,
    ALL_STATUSES, STATUS_DUPLICATE, STATUS_MATCHED, STATUS_MISMATCH,
    STATUS_MISSING_DOI, STATUS_NOT_FOUND, STATUS_PARTIAL, STATUS_TECH_FAIL,
    STATUS_UNRESOLVED, SRC_CROSSREF, SRC_DATACITE, SRC_DOI_ORG,
)
from backend.reference_parser import parse_reference
from config import settings

# (key, label) - the processing screen shows exactly these real steps
STEPS = [
    ("extract_refs", "Extracting references"),
    ("extract_doi", "Extracting DOI"),
    ("crossref", "Checking Crossref"),
    ("datacite", "Checking DataCite"),
    ("resolve", "Resolving DOI"),
    ("search", "Searching for possible DOI matches (missing or mismatched DOI)"),
    ("compare", "Comparing metadata"),
    ("report", "Generating results"),
]

_CORE_FIELDS = {"Title", "Authors", "Year"}


def _noop(*_args, **_kwargs):
    return None


# ------------------------------------------------------------------ parallel helper
def _run_parallel(step, func, items, fallback, emit, workers=None):
    """Run func(item) for every item in a few threads; report real progress."""
    results = {}
    if not items:
        emit(step, "skipped", "nothing to check")
        return results
    emit(step, "running", f"0 of {len(items)} finished")
    with ThreadPoolExecutor(max_workers=workers or settings.MAX_WORKERS) as pool:
        futures = {pool.submit(func, it): it for it in items}
        done = 0
        for fut in as_completed(futures):
            item = futures[fut]
            try:
                results[item] = fut.result()
            except Exception as exc:                      # never let one lookup crash the batch
                results[item] = fallback(exc)
            done += 1
            emit(step, "running", f"{done} of {len(items)} finished")
    emit(step, "done", f"{len(items)} checked")
    return results


def _lookup_fallback(source):
    return lambda exc: LookupResult(source, "error", error_code="INTERNAL_ERROR",
                                    error_message=f"{type(exc).__name__}: {exc}"[:200])


# ------------------------------------------------------------------ assessment of ONE reference
def _check_summary(checks):
    mism = [c for c in checks if c.outcome == "mismatch"]
    unk = [c for c in checks if c.outcome == "unknown" and c.field in _CORE_FIELDS]
    return mism, unk


def _pick_primary(found, resolver):
    """The registry named by doi.org's agency lookup wins; otherwise Crossref first."""
    agency = (resolver.agency or "").lower() if resolver else ""
    for lk in found:
        if lk.source.lower() == agency:
            return lk
    return found[0]


def assess_reference(res: VerificationResult, ref_text: str, crossref, datacite, resolver) -> None:
    """Decide status + explanation for one reference (fills `res` in place)."""
    res.crossref, res.datacite, res.resolver = crossref, datacite, resolver
    lookups = [crossref, datacite]
    for lk in lookups:
        if lk.outcome == "error":
            res.errors.append(error_reporter.make_error(lk.error_code, lk.source, lk.error_message))
    if resolver.outcome == "error":
        res.errors.append(error_reporter.make_error(resolver.error_code, SRC_DOI_ORG, resolver.error_message))

    found = [lk for lk in lookups if lk.outcome == "found"]
    errored = [lk for lk in lookups if lk.outcome == "error"]
    failed_sources = ", ".join(lk.source for lk in errored)

    # ---------------------------------------------------------- a registry has the record
    if found:
        primary = _pick_primary(found, resolver)
        res.primary_source = primary.source
        for lk in found:
            res.checks[lk.source] = compare_reference(ref_text, res.doi_normalized, lk.metadata)
        if errored:
            res.registry_notes.append(
                f"{failed_sources} could not be checked (technical problem); "
                f"the result is based on {primary.source} only.")
        if len(found) == 2:
            diffs = compare_registries(found[0].metadata, found[1].metadata)
            if diffs:
                res.flags.append("Registry disagreement")
                res.registry_notes.extend(diffs)
                res.errors.append(error_reporter.make_error(
                    "REGISTRY_DISAGREEMENT", "Crossref + DataCite", " ".join(diffs)))
        mism, unk = _check_summary(res.checks[primary.source])

        if resolver.outcome == "not_registered":
            res.status = STATUS_UNRESOLVED
            res.explanation = (f"{primary.source} has a record for this DOI, but doi.org says the DOI is "
                               f"not registered, so it cannot be resolved. Please check it manually.")
        elif mism:
            res.status = STATUS_MISMATCH
            res.explanation = (f"The DOI exists ({primary.source}), but your reference differs in: "
                               + "; ".join(f"{c.field} – {c.detail}" for c in mism))
        elif unk or primary.metadata.missing_core_fields():
            res.status = STATUS_PARTIAL
            reasons = [f"{c.field}: {c.detail}" for c in unk]
            if primary.metadata.missing_core_fields():
                res.errors.append(error_reporter.make_error(
                    "INCOMPLETE_METADATA", primary.source,
                    "Missing in record: " + ", ".join(primary.metadata.missing_core_fields())))
            res.explanation = (f"The DOI exists ({primary.source}) and nothing contradicts your reference, "
                               f"but it could not be fully compared. " + " ".join(reasons))
        else:
            res.status = STATUS_MATCHED
            res.explanation = (f"The DOI exists ({primary.source}) and the title, authors and year "
                               f"agree with your reference.")
        if "Registry disagreement" in res.flags:
            res.explanation += " NOTE: Crossref and DataCite disagree – see the details."
        if resolver.outcome == "no_url":
            res.registry_notes.append("doi.org: the DOI has no web address attached.")
        return

    # ---------------------------------------------------------- no registry has the record
    notfound = [lk for lk in lookups if lk.outcome == "not_found"]
    if errored:
        res.status = STATUS_TECH_FAIL
        res.explanation = (f"{failed_sources} could not be reached or refused the request, so this DOI "
                           f"could not be checked. This does NOT mean the DOI is invalid. Please try again later.")
        return
    # both registries answered "not found"
    if resolver.outcome == "not_registered":
        res.status = STATUS_NOT_FOUND
        res.errors.append(error_reporter.make_error("DOI_NOT_FOUND", "Crossref, DataCite, doi.org"))
        res.explanation = "Neither Crossref, DataCite nor doi.org knows this DOI. Please check it for typing mistakes."
    elif resolver.outcome == "registered":
        res.status = STATUS_PARTIAL
        agency = resolver.agency or "another registration agency"
        res.explanation = (f"doi.org confirms the DOI is registered (agency: {agency}), but Crossref and "
                           f"DataCite have no metadata for it, so the reference could not be compared.")
    elif resolver.outcome == "no_url":
        res.status = STATUS_UNRESOLVED
        res.explanation = "The DOI is registered with doi.org but has no web address, so it cannot be resolved."
    else:  # resolver error / not checked
        res.status = STATUS_TECH_FAIL
        res.explanation = ("Crossref and DataCite do not have this DOI, and the doi.org check failed "
                           "technically, so it cannot be said whether the DOI exists. Please try again later.")


def _internal_failure(res: VerificationResult, exc: Exception) -> None:
    res.status = STATUS_TECH_FAIL
    res.errors.append(error_reporter.make_error("INTERNAL_ERROR", "", f"{type(exc).__name__}: {exc}"[:200]))
    res.explanation = "An unexpected problem stopped the check of this reference. Other references are not affected."


# ------------------------------------------------------------------ the batch
def verify_references(refs: list, progress=None) -> BatchResult:
    """Verify a list of Reference objects. `progress(step_key, state, detail)` is optional."""
    start = time.perf_counter()
    http_client.reset_circuit_breaker()       # every batch starts with a clean slate
    emit = progress or _noop
    results = [VerificationResult(index=r.index, original=r.original, text=r.text) for r in refs]
    emit("extract_refs", "done", f"{len(refs)} reference(s)")

    # ---- steps 1-3: DOI extraction + syntax
    emit("extract_doi", "running", "")
    for res in results:
        try:
            ex = extract_doi(res.text)
            parsed = parse_reference(res.text, ex.doi)
            res.title_guess, res.years_found = parsed.title_guess, parsed.years
            if ex.found:
                res.doi, res.other_dois = ex.doi, ex.other_dois
                val = validate_doi(ex.doi)
                res.syntax_valid = val.valid and not ex.loose
                if res.syntax_valid:
                    res.doi_normalized = val.normalized
                else:
                    res.status = STATUS_NOT_FOUND
                    res.errors.append(error_reporter.make_error(
                        "INVALID_DOI_FORMAT", "",
                        val.reason or "The text after 'doi' is not a valid DOI."))
                    res.explanation = ("The DOI is not written in a valid format, so no lookup was made. "
                                       + (val.reason or ""))
        except Exception as exc:
            _internal_failure(res, exc)
    with_doi = sum(1 for r in results if r.doi)
    emit("extract_doi", "done", f"{with_doi} with a DOI, {len(results) - with_doi} without")

    valid = sorted({r.doi_normalized for r in results if r.syntax_valid and r.doi_normalized})

    # ---- steps 4-6: registry lookups (parallel, cached)
    cr = _run_parallel("crossref", crossref_service.fetch_work, valid, _lookup_fallback(SRC_CROSSREF), emit,
                       workers=settings.crossref_workers())
    dc = _run_parallel("datacite", datacite_service.fetch_record, valid, _lookup_fallback(SRC_DATACITE), emit)
    rs = _run_parallel("resolve", doi_resolver.resolve_doi, valid,
                       lambda exc: ResolverResult("error", error_code="INTERNAL_ERROR",
                                                  error_message=f"{type(exc).__name__}: {exc}"[:200]), emit)

    # ---- missing-DOI suggestions
    missing = [r for r in results if not r.doi and not r.status]
    queries = {}
    for r in missing:
        queries[r.index] = parse_reference(r.text).clean_text
    tasks = [(idx, "crossref") for idx in queries] + [(idx, "datacite") for idx in queries]

    def _search(task):
        idx, which = task
        q = missing_doi_detector.build_query(queries[idx])
        return crossref_service.search_works(q) if which == "crossref" else datacite_service.search_records(q)

    sr = _run_parallel("search", _search, tasks,
                       lambda exc: SearchResult("search", "error", error_code="INTERNAL_ERROR",
                                                error_message=f"{type(exc).__name__}: {exc}"[:200]), emit,
                       workers=settings.crossref_workers())   # search tasks include Crossref queries

    # ---- steps 7-8, 10-11: compare + status (each reference independent)
    emit("compare", "running", "")
    for res in results:
        if res.status:                          # already decided (invalid format / internal error)
            res.base_status = res.status
            apply_reference_alerts(res)
            continue
        try:
            if not res.doi:
                res.status = STATUS_MISSING_DOI
                parts = [sr.get((res.index, "crossref")), sr.get((res.index, "datacite"))]
                res.candidates = missing_doi_detector.candidates_from_results(queries[res.index], parts)
                for p in parts:
                    if p is not None and p.outcome == "error":
                        res.search_errors.append(error_reporter.make_error(p.error_code, p.source, p.error_message))
                if res.candidates:
                    res.explanation = (f"No DOI was found in this reference. {len(res.candidates)} possible "
                                       f"match(es) were found. They are SUGGESTIONS only – please review them.")
                elif res.search_errors:
                    res.explanation = ("No DOI was found in this reference, and the search for possible matches "
                                       "had technical problems.")
                else:
                    res.explanation = "No DOI was found in this reference, and no similar record was found."
            else:
                d = res.doi_normalized
                ref_text = parse_reference(res.text, res.doi).clean_text
                assess_reference(res, ref_text, cr[d], dc[d], rs[d])
        except Exception as exc:
            _internal_failure(res, exc)
        res.base_status = res.status
        apply_reference_alerts(res)

    # ---- search for a corrected DOI when the supplied DOI resolves to a DIFFERENT work
    # A registered DOI can still be wrong for the cited publication. Search using the
    # reference text (not the supplied DOI), then present candidates as suggestions only.
    mismatched = [r for r in results if r.base_status == STATUS_MISMATCH and r.doi]
    mismatch_queries = {r.index: parse_reference(r.text, r.doi).clean_text for r in mismatched}
    mismatch_tasks = [(idx, "crossref") for idx in mismatch_queries] + [(idx, "datacite") for idx in mismatch_queries]

    def _search_mismatch(task):
        idx, which = task
        q = missing_doi_detector.build_query(mismatch_queries[idx])
        return crossref_service.search_works(q) if which == "crossref" else datacite_service.search_records(q)

    mismatch_search = (
        _run_parallel(
            "search", _search_mismatch, mismatch_tasks,
            lambda exc: SearchResult("search", "error", error_code="INTERNAL_ERROR",
                                     error_message=f"{type(exc).__name__}: {exc}"[:200]),
            emit, workers=settings.crossref_workers(),
        )
        if mismatch_tasks else {}
    )
    for res in mismatched:
        parts = [mismatch_search.get((res.index, "crossref")),
                 mismatch_search.get((res.index, "datacite"))]
        res.candidates = missing_doi_detector.candidates_from_results(mismatch_queries[res.index], parts)
        for part in parts:
            if part is not None and part.outcome == "error":
                res.search_errors.append(error_reporter.make_error(
                    part.error_code, part.source, part.error_message))
        reliable = [c for c in res.candidates if c.confidence == "High" and c.metadata
                    and c.metadata.doi and c.metadata.title]
        if reliable:
            best = reliable[0]
            res.explanation += (f" A different publication is registered under the supplied DOI. "
                                f"Possible correct DOI for the cited work: {best.doi} "
                                f"({best.source}, {best.match_score:.0f}/100 match). "
                                "This is a suggested correction; verify the publisher record before use.")
        else:
            res.explanation += (" The supplied DOI does not identify the cited reference. "
                                "No sufficiently strong replacement DOI was found; check the exact title "
                                "on Google Scholar and the publisher website.")
    emit("compare", "done", f"{len(results)} compared")

    # ---- step 9 + report: duplicates and summary
    emit("report", "running", "")
    dup = find_duplicates([{"index": r.index, "text": r.text, "doi": r.doi_normalized} for r in results])
    for res in results:
        d = dup[res.index]
        res.related_refs = d["related"]
        res.duplicate_reasons = d["reasons"]
        res.duplicate_of = d["duplicate_of"]
        if d["duplicate_of"] is not None:
            res.status = STATUS_DUPLICATE
            res.explanation = (f"Duplicate of reference {d['duplicate_of']} ({'; '.join(d['reasons'])}). "
                               f"Its own check result was: {res.base_status}.")
            res.flags.append("Duplicate")
        elif d["related"]:
            res.flags.append(f"Repeated in reference(s) {', '.join(map(str, d['related']))}")
    summary = {"Total": len(results)}
    for s in ALL_STATUSES:
        summary[s] = sum(1 for r in results if r.status == s)
    duration = time.perf_counter() - start
    emit("report", "done", f"finished in {duration:.1f} s")
    return BatchResult(results=results, summary=summary, duration_seconds=duration)


def verify_batch(raw_text: str, progress=None) -> BatchResult:
    """Convenience: parse pasted text (may raise InputError) and verify it."""
    return verify_references(parse_input(raw_text), progress)
