"""The airline's booking database - a stand-in for the real reservation system.

The bookings must live OUTSIDE the web server: in the cluster two replicas
answer the same chat, so a rebooking done by pod A must be there when pod B
files the claim. On the laptop it is a SQLite file, in the cluster Postgres.
BOOKINGS_URL picks it, the same way CHECKPOINT_URL does in checkpointer.py.

    uv run bookings.py reset    # put the demo booking back (data/airline.json)
"""

import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

URL = os.environ.get("BOOKINGS_URL", "sqlite:///bookings.sqlite")
POSTGRES = URL.startswith("postgres")
SEED = json.loads((Path(__file__).parent / "data" / "airline.json").read_text())["bookings"]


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
    """Create the table and add the demo booking, if it is not there yet."""
    for attempt in range(5):  # two replicas start at the same time - one of them may lose the race
        try:
            _query("CREATE TABLE IF NOT EXISTS bookings (ref TEXT PRIMARY KEY, data TEXT NOT NULL)")
            for ref, booking in SEED.items():
                _query("INSERT INTO bookings VALUES (?, ?) ON CONFLICT (ref) DO NOTHING", (ref, json.dumps(booking)))
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def reset() -> None:
    init()
    _query("DELETE FROM bookings")
    init()


def get(ref: str) -> dict | None:
    rows = _query("SELECT data FROM bookings WHERE ref = ?", (ref.upper(),))
    return json.loads(rows[0][0]) if rows else None


def save(ref: str, booking: dict) -> None:
    _query("UPDATE bookings SET data = ? WHERE ref = ?", (json.dumps(booking), ref.upper()))


if __name__ == "__main__" and sys.argv[1:] == ["reset"]:
    reset()
    print(f"bookings reset from data/airline.json: {', '.join(SEED)}")
