"""
database/database.py
--------------------
OPTIONAL history feature (off by default).

Privacy design:
* It stores ONLY counts per status, the date and the batch size.
* It NEVER stores pasted reference text, DOIs, titles or authors.
* The user can delete everything at any time (clear()).

Table `batches`:
    id            INTEGER PRIMARY KEY
    created_at    TEXT      ISO date-time (UTC)
    total         INTEGER   number of references checked
    duration_s    REAL      seconds the check took
    counts_json   TEXT      {"Valid and Matched": 3, ...}
"""
import json
import sqlite3
from datetime import datetime, timezone

from config import settings


class HistoryDB:
    def __init__(self, path: str = None):
        self.path = path or settings.DB_PATH
        with self._connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS batches ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, "
                "total INTEGER NOT NULL, duration_s REAL NOT NULL, counts_json TEXT NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.path)

    def save_batch(self, summary: dict, duration_seconds: float) -> None:
        counts = {k: v for k, v in summary.items() if k != "Total"}
        with self._connect() as con:
            con.execute(
                "INSERT INTO batches (created_at, total, duration_s, counts_json) VALUES (?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 int(summary.get("Total", 0)), round(float(duration_seconds), 2), json.dumps(counts)))

    def list_batches(self, limit: int = 20) -> list:
        with self._connect() as con:
            rows = con.execute(
                "SELECT id, created_at, total, duration_s, counts_json FROM batches "
                "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"id": r[0], "created_at": r[1], "total": r[2], "duration_s": r[3],
                 "counts": json.loads(r[4])} for r in rows]

    def clear(self) -> None:
        with self._connect() as con:
            con.execute("DELETE FROM batches")
