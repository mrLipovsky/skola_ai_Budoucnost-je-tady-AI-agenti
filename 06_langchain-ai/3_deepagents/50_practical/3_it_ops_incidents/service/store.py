"""The incidents: the alert, what code saw at that moment, each step of the agent,
the rollback that waits for a person, the report and the checks.

On the laptop a SQLite file, in the cluster Postgres - DATABASE_URL picks it, as
for the checkpoints and the memory (persistence.py).

One alert, one open incident: `open_key` is the alert's fingerprint while the
incident is open, and NULL after. It is UNIQUE, so the database itself drops a
second incident for the same alert - from Alertmanager, from the watcher, or
from a second replica.
"""

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

URL = os.environ.get("DATABASE_URL", "sqlite:///incidents.sqlite")
POSTGRES = URL.startswith("postgres")
COLUMNS = ("id", "fingerprint", "open_key", "status", "alert", "facts", "steps", "pending", "report", "checks",
           "tool_calls", "created", "finished")
JSON = ("alert", "facts", "steps", "pending", "report", "checks", "tool_calls")
OPEN = ("investigating", "waiting")
COOLDOWN = timedelta(minutes=3)   # no new incident for the same alert right after one closed


def _query(sql: str, params: tuple = ()) -> list:
    if POSTGRES:
        import psycopg

        conn = psycopg.connect(URL, autocommit=True)
        sql = sql.replace("?", "%s")
    else:
        conn = sqlite3.connect(URL.removeprefix("sqlite:///"), isolation_level=None, timeout=10)
    with closing(conn):
        cursor = conn.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init() -> None:
    for attempt in range(5):
        try:
            _query("CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, fingerprint TEXT, open_key TEXT UNIQUE, "
                   "status TEXT, alert TEXT, facts TEXT, steps TEXT, pending TEXT, report TEXT, checks TEXT, "
                   "tool_calls TEXT, created TEXT, finished TEXT)")
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def _row(values) -> dict:
    row = dict(zip(COLUMNS, values))
    for name in JSON:
        row[name] = json.loads(row[name]) if row[name] else None
    return row


def open_incident(incident_id: str, fingerprint: str, alert: dict, facts: dict) -> bool:
    """False if an incident for this alert is open, or closed a moment ago."""
    since = (datetime.now(timezone.utc) - COOLDOWN).isoformat(timespec="seconds")
    if _query("SELECT 1 FROM incidents WHERE fingerprint = ? AND finished > ?", (fingerprint, since)):
        return False
    try:
        _query("INSERT INTO incidents VALUES (?, ?, ?, 'investigating', ?, ?, '[]', NULL, NULL, NULL, '[]', ?, NULL)",
               (incident_id, fingerprint, fingerprint, json.dumps(alert), json.dumps(facts), _now()))
        return True
    except Exception:  # the UNIQUE open_key: this alert already has an open incident
        return False


def get(incident_id: str) -> dict | None:
    rows = _query(f"SELECT {', '.join(COLUMNS)} FROM incidents WHERE id = ?", (incident_id,))
    return _row(rows[0]) if rows else None


def latest(limit: int = 20) -> list[dict]:
    return [_row(r) for r in _query(f"SELECT {', '.join(COLUMNS)} FROM incidents ORDER BY created DESC LIMIT {int(limit)}")]


def with_status(status: str) -> list[dict]:
    return [_row(r) for r in _query(f"SELECT {', '.join(COLUMNS)} FROM incidents WHERE status = ?", (status,))]


def add_step(incident_id: str, seconds: float, text: str) -> None:
    row = get(incident_id)
    _query("UPDATE incidents SET steps = ? WHERE id = ?",
           (json.dumps(row["steps"] + [{"s": round(seconds, 1), "text": text}]), incident_id))


def update(incident_id: str, **fields) -> None:
    for name in JSON:
        if name in fields:
            fields[name] = json.dumps(fields[name])
    if fields.get("status") and fields["status"] not in OPEN:
        fields.update(open_key=None, finished=_now())
    sets = ", ".join(f"{name} = ?" for name in fields)
    _query(f"UPDATE incidents SET {sets} WHERE id = ?", (*fields.values(), incident_id))


def clear() -> None:
    _query("DELETE FROM incidents")
