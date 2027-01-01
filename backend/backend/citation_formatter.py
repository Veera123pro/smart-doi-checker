"""Format a verified registry record in common bibliography styles.

This is a practical formatter, not a replacement for the target journal's
style guide. It only uses fields returned by the metadata registry.
"""
import re

STYLES = ["IEEE", "APA", "MLA", "Harvard", "Chicago", "Vancouver"]


def _clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().rstrip(".")


def _authors(meta):
    return [(_clean(a.display or (a.family + (", " + a.given if a.given else "")))) for a in (meta.authors or [])]


def _family(a):
    if "," in a:
        return a.split(",", 1)[0].strip()
    return a.split()[-1] if a else ""


def _initials(a):
    if "," in a:
        given = a.split(",", 1)[1]
    else:
        given = " ".join(a.split()[:-1])
    return "".join(x[0].upper() + "." for x in re.findall(r"[A-Za-zÀ-ÿ]+", given))


def _doi(meta):
    return f"https://doi.org/{meta.doi}" if meta.doi else ""


def format_citation(meta, style="APA", number=1):
    if not meta:
        return "No registry metadata is available; a corrected citation cannot be generated safely."
    style = style if style in STYLES else "APA"
    authors = _authors(meta)
    year = str(meta.year or "n.d.")
    title = _clean(meta.title)
    journal = _clean(meta.container)
    vol = _clean(meta.volume)
    issue = _clean(meta.issue)
    pages = _clean(meta.pages)
    doi = _doi(meta)
    if style == "IEEE":
        names = ", ".join(((_initials(a) + " " + _family(a)).strip()) for a in authors[:6])
        if len(authors) > 6: names += ", et al."
        bits = [names, f'"{title},"', f"{journal}" if journal else "", f"vol. {vol}" if vol else "", f"no. {issue}" if issue else "", f"pp. {pages}" if pages else "", year + ".", f"doi: {meta.doi}." if meta.doi else ""]
        return " ".join(x for x in bits if x)
    if style == "APA":
        if len(authors) > 20: names = ", ".join(authors[:19]) + ", … " + authors[-1]
        else: names = ", & ".join([", ".join(authors[:-1]), authors[-1]]) if len(authors) > 1 else (authors[0] if authors else "")
        parts = [f"{names} ({year})." if names else f"({year}).", f"{title}.", f"{journal}" if journal else ""]
        if vol: parts[-1] += f", {vol}"
        if issue: parts[-1] += f"({issue})"
        if pages: parts[-1] += f", {pages}"
        if doi: parts.append(doi)
        return " ".join(x for x in parts if x)
    if style == "MLA":
        lead = authors[0] if authors else ""
        if len(authors) > 1: lead += ", et al."
        parts = [f'{lead}. "{title}."' if lead else f'"{title}."', f"{journal}" if journal else "", f"vol. {vol}" if vol else "", f"no. {issue}" if issue else "", year + ",", f"pp. {pages}." if pages else "", doi]
        return " ".join(x for x in parts if x)
    if style == "Vancouver":
        names = ", ".join((_family(a) + " " + _initials(a).replace(".", "")) for a in authors[:6])
        if len(authors) > 6: names += ", et al"
        parts = [names + "." if names else "", title + ".", journal + "." if journal else "", f"{year};{vol}" if vol else year, f"({issue})" if issue else "", f":{pages}." if pages else ".", doi]
        return " ".join(x for x in parts if x)
    if style == "Harvard":
        names = ", ".join(authors)
        parts = [f"{names} ({year})" if names else f"({year})", f"'{title}'", f"{journal}" if journal else "", f"{vol}" if vol else "", f"({issue})" if issue else "", f"pp. {pages}" if pages else "", doi]
        return ". ".join(x for x in parts if x)
    # Chicago author-date
    names = ", ".join(authors)
    parts = [f"{names}. {year}." if names else f"{year}.", f'"{title}."', f"{journal}" if journal else "", f"{vol}" if vol else "", f"no. {issue}" if issue else "", f"{pages}" if pages else "", doi]
    return " ".join(x for x in parts if x)
