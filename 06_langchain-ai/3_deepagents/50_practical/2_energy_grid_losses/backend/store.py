"""The analyses: which question, which Job works on it, what the agent does
now (the progress), and the answer when the Job sends it back.

The analyses must live OUTSIDE the web server: the Job's updates can reach
any replica, and a restart must not forget an analysis whose Job still runs.
On the laptop it is a SQLite file, in the cluster Postgres. DATABASE_URL
picks it.
"""

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone

URL = os.environ.get("DATABASE_URL", "sqlite:///analyses.sqlite")
POSTGRES = URL.startswith("postgres")
COLUMNS = ("id", "question", "status", "job", "token", "progress", "result", "created")
EMPTY = {"events": [], "todos": []}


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
            _query("CREATE TABLE IF NOT EXISTS analyses (id TEXT PRIMARY KEY, question TEXT, status TEXT, "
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


def add(analysis_id: str, question: str, token: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _query("INSERT INTO analyses VALUES (?, ?, 'queued', NULL, ?, ?, NULL, ?)",
           (analysis_id, question, token, json.dumps(EMPTY), now))


def get(analysis_id: str) -> dict | None:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM analyses WHERE id = ?", (analysis_id,))
    return _row(rows[0]) if rows else None


def latest(limit: int = 20) -> list[dict]:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM analyses ORDER BY created DESC LIMIT {int(limit)}")
    return [_row(r) for r in rows]


def update(analysis_id: str, **fields) -> None:
    for name in ("progress", "result"):
        if name in fields:
            fields[name] = json.dumps(fields[name])
    sets = ", ".join(f"{name} = ?" for name in fields)
    _query(f"UPDATE analyses SET {sets} WHERE id = ?", (*fields.values(), analysis_id))


def clear() -> None:
    _query("DELETE FROM analyses")
