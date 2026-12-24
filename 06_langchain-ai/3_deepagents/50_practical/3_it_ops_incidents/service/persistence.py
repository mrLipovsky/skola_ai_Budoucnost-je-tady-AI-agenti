"""Where the agent keeps what must outlive one process.

    checkpointer  each step of each incident run. A run that waits for a person
                  waits HERE - so the approval also works after a restart.
    store         the agent's memory (/memories/AGENTS.md), across all incidents.

On the laptop both are a SQLite file, in the cluster Postgres. DATABASE_URL picks it,
as for the incidents table (store.py).
"""

import os
import sqlite3

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

URL = os.environ.get("DATABASE_URL", "sqlite:///incidents.sqlite")
POSTGRES = URL.startswith("postgres")
# A checkpoint can carry code, so it may load only the classes named here.
SERDE = JsonPlusSerializer(allowed_msgpack_modules=[("incident", "IncidentReport"), ("incident", "IncidentContext")])


def open_checkpointer_and_store():
    if POSTGRES:
        from langgraph.checkpoint.postgres import PostgresSaver
        from langgraph.store.postgres import PostgresStore
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        pool = ConnectionPool(URL, kwargs={"autocommit": True, "row_factory": dict_row}, max_size=8, open=True)
        saver, store = PostgresSaver(pool, serde=SERDE), PostgresStore(pool)
    else:
        from langgraph.checkpoint.sqlite import SqliteSaver
        from langgraph.store.sqlite import SqliteStore

        path = URL.removeprefix("sqlite:///")
        # one connection each, shared by the threads of the web server
        saver = SqliteSaver(sqlite3.connect(path, check_same_thread=False), serde=SERDE)
        store = SqliteStore(sqlite3.connect(path, check_same_thread=False, isolation_level=None))
    saver.setup()
    store.setup()
    return saver, store
