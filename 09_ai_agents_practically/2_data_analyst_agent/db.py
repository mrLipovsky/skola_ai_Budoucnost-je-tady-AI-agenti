"""Schema inspection and the SQL safety layer.

>> THE CENTRAL IDEA OF THIS FILE, in one sentence: the check that produces a
>> good error message and the check that provides the guarantee are TWO
>> DIFFERENT CHECKS, and you need both.
>>
>> `looks_safe()` is a keyword screen. It exists to give the agent a specific,
>> actionable error it can correct on the next attempt - "you wrote a DELETE,
>> write a SELECT". It is NOT a security boundary, and it must not be treated
>> as one: SQL is not a regular language, and anyone who has watched a WAF
>> lose an argument with a comment sequence knows how that ends.
>>
>> `read_only_connection()` is the guarantee. SQLite is opened with
>> `mode=ro` at the URI level, so a write is refused by the database engine
>> itself. If every line of the keyword screen were deleted, and the model
>> emitted `DROP TABLE orders`, the data would still be there.
>>
>> Belt and braces, with the braces doing the actual work. That distinction is
>> worth internalising, because the version of this file that only has the
>> regex is the one that ships to production and looks fine right up until it
>> isn't.
"""

import re
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "analytics.db"

# Any query without an explicit LIMIT gets this one. Not for safety - for
# context. A SELECT * over 8,000 order_items would blow the model's window on
# the summarise step, and the analyst never needed 8,000 rows to answer.
DEFAULT_ROW_LIMIT = 200

# Wall-clock ceiling for one query. A cartesian join written by accident is a
# hang, and a hang in an agent loop is indistinguishable from a broken lesson.
QUERY_TIMEOUT_SECONDS = 5.0

_WRITE_KEYWORDS = (
    "insert", "update", "delete", "drop", "alter", "create", "replace",
    "truncate", "attach", "detach", "pragma", "vacuum", "reindex",
)


class UnsafeQuery(Exception):
    """The query was rejected before it reached the database."""


def _strip_sql_comments(sql: str) -> str:
    """Remove -- line comments and /* block */ comments.

    Done BEFORE the keyword screen, because `SELECT 1; /**/ DROP TABLE x`
    hides a second statement from a naive check.
    """
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return sql


def looks_safe(sql: str) -> str:
    """Screen a query and return it with a LIMIT applied.

    Raises UnsafeQuery with a message written to be READ BY THE AGENT - it
    goes straight back into the conversation as the retry prompt, so it says
    what to do instead, not just what was wrong.
    """
    bare = _strip_sql_comments(sql).strip().rstrip(";").strip()

    if not bare:
        raise UnsafeQuery("The query was empty. Write a single SELECT statement.")

    # One statement only. Everything after a `;` is a second statement, and
    # the classic injection is to append one.
    if ";" in bare:
        raise UnsafeQuery(
            "Multiple statements are not allowed. Send exactly one SELECT statement, "
            "with no semicolons."
        )

    lowered = bare.lower()
    if not (lowered.startswith("select") or lowered.startswith("with")):
        raise UnsafeQuery(
            f"Only SELECT queries are allowed - this one starts with "
            f"'{bare.split()[0]}'. Rewrite it as a read-only SELECT."
        )

    # Word-boundary match, so a column called `updated_at` does not trip the
    # `update` keyword. Getting this wrong is the usual reason a keyword
    # screen rejects perfectly good queries and everyone turns it off.
    for kw in _WRITE_KEYWORDS:
        if re.search(rf"\b{kw}\b", lowered):
            raise UnsafeQuery(
                f"The query contains '{kw.upper()}', which modifies data. "
                f"This database is read-only. Answer the question with a SELECT."
            )

    if not re.search(r"\blimit\b", lowered):
        bare = f"{bare}\nLIMIT {DEFAULT_ROW_LIMIT}"

    return bare


def read_only_connection() -> sqlite3.Connection:
    """A connection the database itself will not let you write through.

    `mode=ro` is enforced by SQLite, not by us. This is the guarantee that
    survives a bug in looks_safe().
    """
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    # Interrupt a long-running query. set_progress_handler fires every N
    # VDBE instructions; returning non-zero aborts. This is how you get a
    # timeout on SQLite, which has no query-timeout setting.
    deadline = [0.0]

    import time

    deadline[0] = time.monotonic() + QUERY_TIMEOUT_SECONDS

    def _watchdog() -> int:
        return 1 if time.monotonic() > deadline[0] else 0

    con.set_progress_handler(_watchdog, 10_000)
    return con


def run_query(sql: str) -> tuple[list[str], list[tuple]]:
    """Screen, then execute. Returns (column_names, rows).

    Exceptions are deliberately NOT swallowed - the graph catches them and
    feeds the message back to the model as the next attempt's input.
    """
    safe_sql = looks_safe(sql)
    con = read_only_connection()
    try:
        cur = con.execute(safe_sql)
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description] if cur.description else []
        return columns, [tuple(r) for r in rows]
    finally:
        con.close()


def get_schema() -> str:
    """The full schema as CREATE statements, plus a few sample rows per table.

    >> SAMPLE ROWS ARE NOT PADDING. A schema alone does not tell the model
    >> that `status` holds 'completed'/'cancelled' rather than 1/0, or that
    >> dates are ISO strings rather than epoch integers. Without them the
    >> first attempt reliably guesses wrong, burns a retry, and gets there on
    >> the second - so three cheap rows per table buy back a whole model call.
    """
    con = read_only_connection()
    try:
        tables = [
            r["name"]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        parts = []
        for table in tables:
            ddl = con.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone()["sql"]
            rows = con.execute(f"SELECT * FROM {table} LIMIT 3").fetchall()
            sample = "\n".join("  " + " | ".join(str(v) for v in tuple(r)) for r in rows)
            parts.append(f"{ddl};\n-- sample rows:\n{sample}")
        return "\n\n".join(parts)
    finally:
        con.close()
