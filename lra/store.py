"""Save every run in a small SQLite database, so results can be tracked over time."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  brand TEXT NOT NULL,
  url TEXT NOT NULL,
  total INTEGER NOT NULL,
  brand_cited_share REAL NOT NULL,
  result_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_url ON runs(url, run_at);
"""


def _conn(path: str | None = None) -> sqlite3.Connection:
    c = sqlite3.connect(path or config.DB_PATH)
    c.executescript(SCHEMA)
    return c


def save(result: dict, path: str | None = None) -> int:
    with _conn(path) as c:
        cur = c.execute(
            "INSERT INTO runs(run_at, brand, url, total, brand_cited_share, result_json) VALUES (?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), result["brand"], result["url"],
             result["total"], result["brand_cited_share"], json.dumps(result, ensure_ascii=False)),
        )
        return cur.lastrowid


def history(url: str, path: str | None = None) -> list[dict]:
    """Every run for one page, oldest first: shows whether the fixes worked."""
    with _conn(path) as c:
        rows = c.execute(
            "SELECT run_at, total, brand_cited_share FROM runs WHERE url=? ORDER BY run_at", (url,)
        ).fetchall()
    return [{"run_at": r[0], "total": r[1], "brand_cited_share": r[2]} for r in rows]
