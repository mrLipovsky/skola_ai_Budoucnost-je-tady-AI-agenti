"""The insurer's claims register - a stand-in for the real claims system.

The graph reads it (is there already a claim for this policy and date?) and
writes it (approved or rejected, and how much). It lives OUTSIDE the web
server: two replicas must see the same claims. On the laptop it is a SQLite
file, in the cluster Postgres. CLAIMS_URL picks it, the same way
CHECKPOINT_URL does in checkpointer.py.

    uv run claims.py reset    # delete every claim
"""

import json
import os
import secrets
import sqlite3
import sys
import time
from contextlib import closing
from datetime import UTC, datetime

URL = os.environ.get("CLAIMS_URL", "sqlite:///claims.sqlite")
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
            _query(
                "CREATE TABLE IF NOT EXISTS claims (id TEXT PRIMARY KEY, policy_id TEXT NOT NULL, "
                "loss_date TEXT, status TEXT NOT NULL, payout_eur REAL, created_at TEXT NOT NULL, text TEXT NOT NULL)"
            )
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def reset() -> None:
    init()
    _query("DELETE FROM claims")


def create(policy_id: str, text: str) -> str:
    claim_id = f"CLM-{secrets.token_hex(3).upper()}"  # random: two replicas never pick the same id
    now = datetime.now(UTC).isoformat(timespec="seconds")
    _query("INSERT INTO claims VALUES (?, ?, NULL, 'received', NULL, ?, ?)", (claim_id, policy_id.upper(), now, text))
    return claim_id


def update(claim_id: str, **fields) -> None:
    for name, value in fields.items():  # only our own column names come here, never user input
        _query(f"UPDATE claims SET {name} = ? WHERE id = ?", (value, claim_id))


def same_loss(policy_id: str, loss_date: str, exclude: str) -> list[str]:
    """Other claims for the same policy and the same day - a duplicate, or a second try."""
    rows = _query("SELECT id FROM claims WHERE policy_id = ? AND loss_date = ? AND id <> ?",
                  (policy_id.upper(), loss_date, exclude))
    return [row[0] for row in rows]


def all_claims() -> list[dict]:
    rows = _query("SELECT id, policy_id, loss_date, status, payout_eur, created_at, text FROM claims "
                  "ORDER BY created_at DESC")
    names = ("id", "policy_id", "loss_date", "status", "payout_eur", "created_at", "text")
    return [dict(zip(names, row)) for row in rows]


if __name__ == "__main__" and sys.argv[1:] == ["reset"]:
    reset()
    print(json.dumps({"claims": "deleted"}))
