"""Where the graph keeps each claim: every step, and a claim that waits for an adjuster.

CHECKPOINT_URL picks the store:
- sqlite:///checkpoints.sqlite (the default): a file on the laptop, no server.
- postgresql://claims@postgres:5432/claims: in the cluster. Every replica
  sees every claim, and a pod restart loses nothing. The password is not in
  the URL - psycopg reads it from the PGPASSWORD variable (a Secret).

Why not a SQLite file on a Kubernetes volume? A normal volume attaches to one
node only, so a second pod cannot use it. And SQLite locks are not safe on a
network filesystem (https://www.sqlite.org/useovernet.html).
"""

import asyncio
import os
from contextlib import asynccontextmanager

URL = os.environ.get("CHECKPOINT_URL", "sqlite:///checkpoints.sqlite")


@asynccontextmanager
async def open_checkpointer():
    if URL.startswith("postgres"):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        # one connection per pod - enough here; for heavy traffic pass a psycopg_pool instead
        async with AsyncPostgresSaver.from_conn_string(URL) as saver:
            for attempt in range(5):  # two replicas create the tables at the same time
                try:
                    await saver.setup()
                    break
                except Exception:
                    if attempt == 4:
                        raise
                    await asyncio.sleep(1)
            yield saver
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        async with AsyncSqliteSaver.from_conn_string(URL.removeprefix("sqlite:///")) as saver:
            yield saver
