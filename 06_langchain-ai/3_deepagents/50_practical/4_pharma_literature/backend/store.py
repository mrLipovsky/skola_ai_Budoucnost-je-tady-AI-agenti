"""Two tables: the runs (one per weekly check) and the cases (the doctor's queue).

    runs   which week, which Job works on it, what the agents do now, the report
    cases  one row per case the agents found - waiting for a safety doctor, then
           confirmed or rejected, by whom, when, and why

A case is not reported to the authority because a model found it. The doctor
decides, and the table keeps who decided - an audit trail. On the laptop a
SQLite file, in the cluster Postgres. DATABASE_URL picks it.
"""

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone

URL = os.environ.get("DATABASE_URL", "sqlite:///pharmacovigilance.sqlite")
POSTGRES = URL.startswith("postgres")
RUNS = ("id", "week", "trigger", "status", "job", "token", "progress", "result", "created")
CASES = ("id", "run_id", "pmid", "title", "assessment", "code_check", "status", "decided_by", "note", "decided", "created")
EMPTY = {"events": [], "assessed": [], "grader": []}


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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init() -> None:
    for attempt in range(5):  # two replicas start at the same time - one of them may lose the race
        try:
            _query("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, week TEXT, trigger TEXT, status TEXT, "
                   "job TEXT, token TEXT, progress TEXT, result TEXT, created TEXT)")
            # one case per paper and run: a retried result POST adds nothing
            _query("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, run_id TEXT, pmid TEXT, title TEXT, "
                   "assessment TEXT, code_check TEXT, status TEXT, decided_by TEXT, note TEXT, decided TEXT, "
                   "created TEXT, UNIQUE (run_id, pmid))")
            return
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1)


def _run(values) -> dict:
    row = dict(zip(RUNS, values))
    row["week"] = json.loads(row["week"])
    row["progress"] = json.loads(row["progress"])
    row["result"] = json.loads(row["result"]) if row["result"] else None
    return row


def _case(values) -> dict:
    row = dict(zip(CASES, values))
    row["assessment"] = json.loads(row["assessment"])
    row["code_check"] = json.loads(row["code_check"])
    return row


def add_run(run_id: str, week: list[str], trigger: str, token: str) -> None:
    _query("INSERT INTO runs VALUES (?, ?, ?, 'queued', NULL, ?, ?, NULL, ?)",
           (run_id, json.dumps(week), trigger, token, json.dumps(EMPTY), _now()))


def get_run(run_id: str) -> dict | None:
    rows = _query(f"SELECT {', '.join(RUNS)} FROM runs WHERE id = ?", (run_id,))
    return _run(rows[0]) if rows else None


def latest_runs(limit: int = 10) -> list[dict]:
    return [_run(r) for r in _query(f"SELECT {', '.join(RUNS)} FROM runs ORDER BY created DESC LIMIT {int(limit)}")]


def update_run(run_id: str, **fields) -> None:
    for name in ("progress", "result"):
        if name in fields:
            fields[name] = json.dumps(fields[name])
    sets = ", ".join(f"{name} = ?" for name in fields)
    _query(f"UPDATE runs SET {sets} WHERE id = ?", (*fields.values(), run_id))


def add_case(case_id: str, run_id: str, pmid: str, title: str, assessment: dict, code_check: dict) -> None:
    try:
        _query("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?, 'to_review', NULL, NULL, NULL, ?)",
               (case_id, run_id, pmid, title, json.dumps(assessment), json.dumps(code_check), _now()))
    except Exception:  # UNIQUE (run_id, pmid): this case is in the queue already
        pass


def cases(limit: int = 50) -> list[dict]:
    rows = _query(f"SELECT {', '.join(CASES)} FROM cases ORDER BY status = 'to_review' DESC, created DESC LIMIT {int(limit)}")
    return [_case(r) for r in rows]


def get_case(case_id: str) -> dict | None:
    rows = _query(f"SELECT {', '.join(CASES)} FROM cases WHERE id = ?", (case_id,))
    return _case(rows[0]) if rows else None


def decide(case_id: str, status: str, decided_by: str, note: str) -> None:
    _query("UPDATE cases SET status = ?, decided_by = ?, note = ?, decided = ? WHERE id = ?",
           (status, decided_by, note, _now(), case_id))


def clear() -> None:
    _query("DELETE FROM runs")
    _query("DELETE FROM cases")
