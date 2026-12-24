"""Where the triage runs live: finished ones, and the ones paused for an analyst.

CHECKPOINT_URL picks the store:
- sqlite:///checkpoints.sqlite (the default): a file on the laptop, no server.
- postgresql://fraud@postgres:5432/fraud: in the cluster. Every pod sees
  every run: the CronJob pod writes them, the fraud queue reads and resumes
  them. The password is not in the URL - psycopg reads it from the
  PGPASSWORD variable (a Secret).

Why not a SQLite file on a Kubernetes volume? A normal volume attaches to one
node only, so a second pod cannot use it. And SQLite locks are not safe on a
network filesystem (https://www.sqlite.org/useovernet.html).
"""

import asyncio
import os
from contextlib import asynccontextmanager

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

URL = os.environ.get("CHECKPOINT_URL", "sqlite:///checkpoints.sqlite")

# The finished report (agent.TriageReport) is saved in the checkpoint too.
# Name the class, so loading it back is allowed: LangGraph warns about - and
# will block - classes that nobody allowed (code could hide in a checkpoint).
SERDE = JsonPlusSerializer(allowed_msgpack_modules=[("agent", "TriageReport")])


@asynccontextmanager
async def open_checkpointer():
    if URL.startswith("postgres"):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        # one connection per pod - enough here; for heavy traffic pass a psycopg_pool instead
        async with AsyncPostgresSaver.from_conn_string(URL, serde=SERDE) as saver:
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
        import aiosqlite
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        async with aiosqlite.connect(URL.removeprefix("sqlite:///")) as conn:
            yield AsyncSqliteSaver(conn, serde=SERDE)
