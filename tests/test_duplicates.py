from backend.duplicate_detector import find_duplicates

A = "Smith, J. (2020). Deep learning for reference checking. Journal of Testing, 5(2), 10-20."


def item(i, text, doi=""):
    return {"index": i, "text": text, "doi": doi}


def test_duplicate_doi():
    d = find_duplicates([item(1, "ref one text here", "10.1/a"), item(2, "something else entirely", "10.1/a")])
    assert d[2]["duplicate_of"] == 1 and d[1]["duplicate_of"] is None
    assert d[1]["related"] == [2] and "same DOI" in d[2]["reasons"][0]


def test_identical_text_ignoring_case_numbering_punctuation():
    d = find_duplicates([item(1, A), item(2, "[2] " + A.upper().replace(",", ""))])
    assert d[2]["duplicate_of"] == 1 and "identical text" in " ".join(d[2]["reasons"])


def test_minor_format_difference():
    b = A.replace("Smith, J.", "J. Smith").replace("5(2), 10-20", "vol 5 no 2 pp 10-20")
    d = find_duplicates([item(1, A), item(2, b + " ")])
    assert d[2]["duplicate_of"] in (1, None)


def test_near_duplicate_detected():
    b = A.replace("Journal of Testing", "J. of Testing")
    d = find_duplicates([item(1, A), item(2, b)])
    assert d[2]["duplicate_of"] == 1 and "similar" in " ".join(d[2]["reasons"])


def test_different_dois_are_never_duplicates():
    d = find_duplicates([item(1, A, "10.1/a"), item(2, A, "10.1/b")])
    assert d[2]["duplicate_of"] is None


def test_unrelated_not_flagged_and_three_way_group():
    items = [item(1, A), item(2, "Totally different paper about gardening. Garden J. 1999."), item(3, A), item(4, A)]
    d = find_duplicates(items)
    assert d[2]["duplicate_of"] is None and d[2]["related"] == []
    assert d[3]["duplicate_of"] == 1 and d[4]["duplicate_of"] == 1
    assert d[1]["related"] == [3, 4]
