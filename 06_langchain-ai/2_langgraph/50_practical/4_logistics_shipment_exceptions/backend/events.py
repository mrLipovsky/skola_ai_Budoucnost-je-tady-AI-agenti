"""The carrier events: what arrived, which worker handles it, and how it ended.

The web server writes a row, a worker updates it. They are different pods, so
the rows must live OUTSIDE both: a SQLite file on the laptop, Postgres in the
cluster. EVENTS_URL picks it.

event_id is the primary key: a carrier that sends the same event twice (they
do - webhooks are "at least once") gets no second run.
"""

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime

URL = os.environ.get("EVENTS_URL", "sqlite:///events.sqlite")
POSTGRES = URL.startswith("postgres")
COLUMNS = ("id", "shipment_id", "code", "text", "received", "status", "worker", "outcome", "updated")


def _query(sql: str, params: tuple = ()) -> tuple[list, int]:
    if POSTGRES:
        import psycopg  # only needed in the cluster; the password comes from PGPASSWORD

        conn = psycopg.connect(URL, autocommit=True)
        sql = sql.replace("?", "%s")  # psycopg writes a parameter as %s
    else:
        conn = sqlite3.connect(URL.removeprefix("sqlite:///"), isolation_level=None, timeout=10)
    with closing(conn):
        cursor = conn.execute(sql, params)
        return (cursor.fetchall() if cursor.description else []), cursor.rowcount


def init() -> None:
    for attempt in range(5):  # several pods start at the same time - one of them may lose the race
        try:
            _query("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, shipment_id TEXT, code TEXT, text TEXT, "
                   "received TEXT, status TEXT, worker TEXT, outcome TEXT, updated TEXT)")
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def add(event: dict) -> bool:
    """False = we have this event_id already (a duplicate webhook)."""
    _, inserted = _query("INSERT INTO events VALUES (?, ?, ?, ?, ?, 'queued', NULL, NULL, ?) ON CONFLICT (id) DO NOTHING",
                         (event["event_id"], event["shipment_id"], event["code"], event["text"], event["received"], _now()))
    return inserted == 1


def get(event_id: str) -> dict | None:
    rows, _ = _query(f"SELECT {', '.join(COLUMNS)} FROM events WHERE id = ?", (event_id,))
    return _row(rows[0]) if rows else None


def latest(limit: int = 50) -> list[dict]:
    rows, _ = _query(f"SELECT {', '.join(COLUMNS)} FROM events ORDER BY updated DESC LIMIT {int(limit)}")
    return [_row(r) for r in rows]


def update(event_id: str, **fields) -> None:
    if "outcome" in fields:
        fields["outcome"] = json.dumps(fields["outcome"])
    fields["updated"] = _now()
    sets = ", ".join(f"{name} = ?" for name in fields)
    _query(f"UPDATE events SET {sets} WHERE id = ?", (*fields.values(), event_id))


def clear() -> list[str]:
    rows, _ = _query("SELECT id FROM events")
    _query("DELETE FROM events")
    return [r[0] for r in rows]


def _row(values) -> dict:
    row = dict(zip(COLUMNS, values))
    row["outcome"] = json.loads(row["outcome"]) if row["outcome"] else None
    row["event_id"] = row["id"]
    return row
