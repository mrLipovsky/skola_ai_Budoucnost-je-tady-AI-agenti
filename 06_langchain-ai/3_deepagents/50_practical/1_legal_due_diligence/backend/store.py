"""The reviews: which data room, which Job works on it, what the agent does
now (the progress), and the memo when the Job sends it back.

The reviews must live OUTSIDE the web server: the Job's updates can reach
any replica, and a restart must not forget a review whose Job still runs.
On the laptop it is a SQLite file, in the cluster Postgres. DATABASE_URL
picks it.
"""

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone

URL = os.environ.get("DATABASE_URL", "sqlite:///reviews.sqlite")
POSTGRES = URL.startswith("postgres")
COLUMNS = ("id", "dataroom_id", "status", "job", "token", "progress", "result", "created")


def _query(sql: str, params: tuple = ()) -> list:
    if POSTGRES:
        import psycopg  # only needed in the cluster; the password comes from PGPASSWORD

        conn = psycopg.connect(URL, autocommit=True)
        sql = sql.replace("?", "%s")  # psycopg writes a parameter as %s
    else:
        conn = sqlite3.connect(URL.removeprefix("sqlite:///"), isolation_level=None)
    with closing(conn):
        cursor = conn.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def init() -> None:
    for attempt in range(5):  # two replicas start at the same time - one of them may lose the race
        try:
            _query("CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, dataroom_id TEXT, status TEXT, "
                   "job TEXT, token TEXT, progress TEXT, result TEXT, created TEXT)")
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def _row(values) -> dict:
    row = dict(zip(COLUMNS, values))
    row["progress"] = json.loads(row["progress"])
    row["result"] = json.loads(row["result"]) if row["result"] else None
    return row


def add(review_id: str, dataroom_id: str, token: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    progress = json.dumps({"events": [], "started": [], "reviewed": [], "todos": []})
    _query("INSERT INTO reviews VALUES (?, ?, 'queued', NULL, ?, ?, NULL, ?)", (review_id, dataroom_id, token, progress, now))


def get(review_id: str) -> dict | None:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM reviews WHERE id = ?", (review_id,))
    return _row(rows[0]) if rows else None


def latest(limit: int = 20) -> list[dict]:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM reviews ORDER BY created DESC LIMIT {int(limit)}")
    return [_row(r) for r in rows]


def update(review_id: str, **fields) -> None:
    for name in ("progress", "result"):
        if name in fields:
            fields[name] = json.dumps(fields[name])
    sets = ", ".join(f"{name} = ?" for name in fields)
    _query(f"UPDATE reviews SET {sets} WHERE id = ?", (*fields.values(), review_id))


def clear() -> None:
    _query("DELETE FROM reviews")
