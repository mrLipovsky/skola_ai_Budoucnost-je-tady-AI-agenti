"""Where both memories live: one database, two parts.

    checkpointer   short-term   the messages of every chat (one thread per chat)
    store          long-term    the facts of every user (+ the app's users and chats)

DATABASE_URL picks the database:
- sqlite:///memory.sqlite (the default): a file on the laptop, no server.
- postgresql://assistant@postgres:5432/assistant: in the cluster. Every replica
  sees every chat and every fact, and a pod restart loses nothing. The password
  is not in the URL - psycopg reads it from the PGPASSWORD variable (a Secret).

Why not a SQLite file on a Kubernetes volume? A normal volume attaches to one
node only, so a second pod cannot use it. And SQLite locks are not safe on a
network filesystem (https://www.sqlite.org/useovernet.html).
"""

import asyncio
import os
from contextlib import asynccontextmanager

URL = os.environ.get("DATABASE_URL", "sqlite:///memory.sqlite")


async def setup(*parts) -> None:
    for attempt in range(5):  # two replicas create the tables at the same time
        try:
            for part in parts:
                await part.setup()  # creates the tables - safe to repeat
            return
        except Exception:
            if attempt == 4:
                raise
            await asyncio.sleep(1)


@asynccontextmanager
async def open_memory():
    """Yields (checkpointer, store) - both in the same database."""
    if URL.startswith("postgres"):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from langgraph.store.postgres.aio import AsyncPostgresStore

        # one connection each per pod - enough here; for heavy traffic pass a psycopg_pool instead
        async with (
            AsyncPostgresSaver.from_conn_string(URL) as checkpointer,
            AsyncPostgresStore.from_conn_string(URL) as store,
        ):
            await setup(checkpointer, store)
            yield checkpointer, store
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        from langgraph.store.sqlite.aio import AsyncSqliteStore

        path = URL.removeprefix("sqlite:///")
        async with (
            AsyncSqliteSaver.from_conn_string(path) as checkpointer,
            AsyncSqliteStore.from_conn_string(path) as store,
        ):
            await setup(checkpointer, store)
            yield checkpointer, store
