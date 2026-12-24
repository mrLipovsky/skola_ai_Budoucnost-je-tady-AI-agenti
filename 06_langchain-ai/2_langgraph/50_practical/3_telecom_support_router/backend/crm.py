"""The operator's CRM - a stand-in for the real one: what the agents DID.

Credits, line resets and tickets for people. They must live OUTSIDE the web
server: pod A gives a credit, pod B must know it when the customer asks again.
On the laptop it is a SQLite file, in the cluster Postgres. CRM_URL picks it,
the same way CHECKPOINT_URL does in checkpointer.py.
"""

import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime

URL = os.environ.get("CRM_URL", "sqlite:///crm.sqlite")
POSTGRES = URL.startswith("postgres")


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
            _query("CREATE TABLE IF NOT EXISTS actions (id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, "
                   "kind TEXT NOT NULL, data TEXT NOT NULL, created TEXT NOT NULL)")
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def reset() -> None:
    init()
    _query("DELETE FROM actions")


def record(customer_id: str, kind: str, data: dict) -> str:
    action_id = f"{kind[0].upper()}-{secrets.token_hex(3).upper()}"  # T-... ticket, C-... credit, R-... reset
    now = datetime.now(UTC).isoformat(timespec="seconds")
    _query("INSERT INTO actions VALUES (?, ?, ?, ?, ?)", (action_id, customer_id, kind, json.dumps(data), now))
    return action_id


def actions(customer_id: str | None = None, kind: str | None = None) -> list[dict]:
    rows = _query("SELECT id, customer_id, kind, data, created FROM actions ORDER BY created DESC")
    found = [{"id": r[0], "customer_id": r[1], "kind": r[2], "data": json.loads(r[3]), "created": r[4]} for r in rows]
    return [a for a in found if customer_id in (None, a["customer_id"]) and kind in (None, a["kind"])]
