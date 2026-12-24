"""Where the graph keeps each event's run: every step, and the runs that wait for ops.

One event = one thread (thread_id = event_id). The web server and the workers
are different pods, and a run can stop on one worker and go on on another -
so the store is OUTSIDE them all. CHECKPOINT_URL picks it:
- sqlite:///checkpoints.sqlite (the default): a file on the laptop, no server.
- postgresql://logistics@postgres:5432/logistics: in the cluster. The password
  is not in the URL - psycopg reads it from the PGPASSWORD variable (a Secret).

Sync, not async: a Celery task is plain Python. A worker runs several tasks in
threads at once, so Postgres gets a connection POOL, not one connection.
"""

import os
import sqlite3
import time

URL = os.environ.get("CHECKPOINT_URL", "sqlite:///checkpoints.sqlite")
_saver = None


def get_checkpointer():
    global _saver
    if _saver is not None:
        return _saver
    if URL.startswith("postgres"):
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        pool = ConnectionPool(URL, max_size=8, open=True,
                              kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
        _saver = PostgresSaver(pool)
        for attempt in range(5):  # several pods create the tables at the same time
            try:
                _saver.setup()
                break
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(1)
    else:
        from langgraph.checkpoint.sqlite import SqliteSaver

        # the API and the worker are two processes on one file - SQLite locks it for each write
        _saver = SqliteSaver(sqlite3.connect(URL.removeprefix("sqlite:///"), check_same_thread=False, timeout=10))
    return _saver
