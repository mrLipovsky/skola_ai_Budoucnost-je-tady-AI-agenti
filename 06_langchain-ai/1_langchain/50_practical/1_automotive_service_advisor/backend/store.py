"""The service desk's requests: what the customer wrote, which Job works on
it, and the repair order when the Job sends it back.

The requests must live OUTSIDE the web server: the Job's answer can reach
any replica, and a restart must not forget a request whose Job still runs.
On the laptop it is a SQLite file, in the cluster Postgres. DATABASE_URL
picks it.
"""

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone

URL = os.environ.get("DATABASE_URL", "sqlite:///requests.sqlite")
POSTGRES = URL.startswith("postgres")
COLUMNS = ("id", "text", "status", "job", "token", "result", "created")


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
            _query("CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, text TEXT, status TEXT, "
                   "job TEXT, token TEXT, result TEXT, created TEXT)")
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def _row(values) -> dict:
    row = dict(zip(COLUMNS, values))
    row["result"] = json.loads(row["result"]) if row["result"] else None
    return row


def add(request_id: str, text: str, token: str) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _query("INSERT INTO requests VALUES (?, ?, 'queued', NULL, ?, NULL, ?)", (request_id, text, token, now))


def get(request_id: str) -> dict | None:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM requests WHERE id = ?", (request_id,))
    return _row(rows[0]) if rows else None


def latest(limit: int = 20) -> list[dict]:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM requests ORDER BY created DESC LIMIT {int(limit)}")
    return [_row(r) for r in rows]


def update(request_id: str, **fields) -> None:
    if "result" in fields:
        fields["result"] = json.dumps(fields["result"])
    sets = ", ".join(f"{name} = ?" for name in fields)
    _query(f"UPDATE requests SET {sets} WHERE id = ?", (*fields.values(), request_id))


def clear() -> None:
    _query("DELETE FROM requests")
