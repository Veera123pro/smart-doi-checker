import sqlite3

from database.database import HistoryDB


def test_history_stores_counts_only_and_can_be_cleared(tmp_path):
    path = str(tmp_path / "h.sqlite3")
    db = HistoryDB(path)
    db.save_batch({"Total": 3, "Valid and Matched": 2, "Missing DOI": 1}, 4.256)
    rows = db.list_batches()
    assert rows[0]["total"] == 3 and rows[0]["counts"]["Valid and Matched"] == 2 and rows[0]["duration_s"] == 4.26
    # nothing but counts exists in the file
    cols = [r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(batches)")]
    assert cols == ["id", "created_at", "total", "duration_s", "counts_json"]
    db.clear()
    assert db.list_batches() == []
