"""The screenings: which opening, which Job works on it, how far its graph is,
and the shortlist when the Job sends it back.

The screenings must live OUTSIDE the web server: the Job's answer can reach
any replica, and a restart must not forget a screening whose Job still runs.
On the laptop it is a SQLite file, in the cluster Postgres. DATABASE_URL
picks it.
"""

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone

URL = os.environ.get("DATABASE_URL", "sqlite:///screenings.sqlite")
POSTGRES = URL.startswith("postgres")
COLUMNS = ("id", "opening_id", "status", "job", "token", "result", "created", "progress")
JSON_COLUMNS = ("result", "progress")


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
            _query("CREATE TABLE IF NOT EXISTS screenings (id TEXT PRIMARY KEY, opening_id TEXT, status TEXT, "
                   "job TEXT, token TEXT, result TEXT, created TEXT, progress TEXT)")
            break
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)
    try:  # a database from before the live graph: add the column
        _query("ALTER TABLE screenings ADD COLUMN progress TEXT")
    except Exception:
        pass  # it is there already


def _row(values) -> dict:
    row = dict(zip(COLUMNS, values))
    for name in JSON_COLUMNS:
        row[name] = json.loads(row[name]) if row[name] else None
    return row


def add(screening_id: str, opening_id: str, token: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _query("INSERT INTO screenings VALUES (?, ?, 'queued', NULL, ?, NULL, ?, NULL)", (screening_id, opening_id, token, now))


def get(screening_id: str) -> dict | None:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM screenings WHERE id = ?", (screening_id,))
    return _row(rows[0]) if rows else None


def latest(limit: int = 20) -> list[dict]:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM screenings ORDER BY created DESC LIMIT {int(limit)}")
    return [_row(r) for r in rows]


def update(screening_id: str, **fields) -> None:
    for name in JSON_COLUMNS:
        if fields.get(name) is not None:
            fields[name] = json.dumps(fields[name])
    sets = ", ".join(f"{name} = ?" for name in fields)
    _query(f"UPDATE screenings SET {sets} WHERE id = ?", (*fields.values(), screening_id))


def clear() -> None:
    _query("DELETE FROM screenings")
