from backend.literature_search import search_publications
from backend.models import Author, Metadata


def test_search_merges_and_deduplicates_registry_results(monkeypatch):
    a = Metadata(source="Crossref", doi="10.1/a", title="Paper A", authors=[Author(family="Smith")], year=2020)
    duplicate = Metadata(source="DataCite", doi="10.1/a", title="Paper A", authors=[Author(family="Smith")], year=2020)
    b = Metadata(source="DataCite", doi="10.1/b", title="Paper B", authors=[Author(family="Jones")], year=2021)
    monkeypatch.setattr("backend.literature_search._crossref_search", lambda q, n: ([a], ""))
    monkeypatch.setattr("backend.literature_search._datacite_search", lambda q, n: ([duplicate, b], ""))
    result = search_publications("research topic", 15)
    assert [x.doi for x in result["items"]] == ["10.1/a", "10.1/b"]
    assert result["errors"] == []


def test_search_rejects_short_query(monkeypatch):
    monkeypatch.setattr("backend.literature_search._crossref_search", lambda *a: (_ for _ in ()).throw(AssertionError()))
    result = search_publications("ab", 20)
    assert result["items"] == [] and result["errors"]


def test_search_caps_result_limit_at_twenty_and_fetches_wider_pool(monkeypatch):
    calls = []
    monkeypatch.setattr("backend.literature_search._crossref_search", lambda q, n: (calls.append(n) or [], ""))
    monkeypatch.setattr("backend.literature_search._datacite_search", lambda q, n: ([], ""))
    search_publications("valid query", 99)
    assert calls == [100]


def test_year_filter_between_uses_publication_years(monkeypatch):
    online_print = Metadata(source="Crossref", doi="10.1/a", title="A", authors=[Author(family="A")],
                            year=2022, publication_years=[2021, 2022])
    old = Metadata(source="Crossref", doi="10.1/b", title="B", authors=[Author(family="B")], year=2018)
    monkeypatch.setattr("backend.literature_search._crossref_search", lambda q, n: ([online_print, old], ""))
    monkeypatch.setattr("backend.literature_search._datacite_search", lambda q, n: ([], ""))
    result = search_publications("research topic", 20, "Between years", 2021, 2023)
    assert [x.doi for x in result["items"]] == ["10.1/a"]


def test_incomplete_registry_records_are_excluded(monkeypatch):
    incomplete = Metadata(source="Crossref", doi="10.1/a", title="A", year=2020)
    monkeypatch.setattr("backend.literature_search._crossref_search", lambda q, n: ([incomplete], ""))
    monkeypatch.setattr("backend.literature_search._datacite_search", lambda q, n: ([], ""))
    result = search_publications("research topic", 20)
    assert result["items"] == []
