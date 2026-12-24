"""Short-term + long-term memory in ONE Postgres - the production setup.

    PostgresSaver   short-term   the messages of every thread   (lesson 15)
    PostgresStore   long-term    the facts of every user, + vectors (pgvector)

Run this script twice. Run 1 (thread "jana-monday") tells the agent about Jana.
Run 2 is a new process AND a new thread ("jana-friday"): nothing in RAM, no old
messages. The agent still knows her, because the facts live in Postgres.

    docker --context podman compose -f ../15_agent_short_term_memory/docker-compose.yml up -d
    uv run 4_postgres.py            # run it 2 times
    uv run 4_postgres.py --forget   # delete Jana's facts and threads
"""

import os
import sys

import psycopg
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore

from embeddings import INDEX
from memory_tools import Context, namespace, relevant_memories, remember

load_dotenv()

POSTGRES_URL = os.environ.get(
    "POSTGRES_URL", "postgresql://postgres:Heslo_1234@localhost:5436/memory"
)

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

THREADS = ["jana-monday", "jana-friday"]


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


with (
    PostgresSaver.from_conn_string(POSTGRES_URL) as checkpointer,
    PostgresStore.from_conn_string(POSTGRES_URL, index=INDEX) as store,
):
    checkpointer.setup()  # tables for threads (safe to repeat)
    store.setup()  # tables for facts + the pgvector extension (safe to repeat)

    agent = create_agent(
        model=llm,
        tools=[remember],
        middleware=[relevant_memories],
        context_schema=Context,
        checkpointer=checkpointer,  # short-term
        store=store,  # long-term
    )

    def ask(text: str, thread_id: str) -> None:
        print(f"\n[jana / {thread_id}] YOU: {text}")
        result = agent.invoke(
            {"messages": [{"role": "user", "content": text}]},
            config={"configurable": {"thread_id": thread_id}},
            context=Context(user_id="jana"),
        )
        print(f"AGENT: {result['messages'][-1].text}")

    if "--forget" in sys.argv:
        for item in store.search(namespace("jana"), limit=1000):
            store.delete(namespace("jana"), item.key)
        for thread_id in THREADS:
            checkpointer.delete_thread(thread_id)
        print("Jana's facts and threads are deleted. Run the script again to start over.")
        sys.exit()

    facts = store.search(namespace("jana"), limit=1000)

    if not facts:
        title("Run 1 - thread 'jana-monday'. Jana tells the agent about herself")
        ask(
            "Hi! I am Jana. I live in Brno, I have a dog called Rex, I am vegetarian, "
            "and my brother Tomas looks after Rex when I travel.",
            thread_id="jana-monday",
        )
        print("\nNow stop here and run the script again:  uv run 4_postgres.py")
    else:
        title(f"Run 2+ - a new process, a new thread, {len(facts)} facts in Postgres")
        ask("Suggest a dinner for me tonight.", thread_id="jana-friday")
        ask("Who looks after my dog while I am away?", thread_id="jana-friday")

# --- look inside Postgres with plain SQL ------------------------------------------
title("What is inside Postgres")

with psycopg.connect(POSTGRES_URL) as conn:
    print("  table store - long-term (the namespace becomes the text 'memories.jana'):")
    for key, fact in conn.execute(
        "SELECT key, value->>'fact' FROM store WHERE prefix = %s ORDER BY created_at",
        [".".join(namespace("jana"))],
    ):
        print(f"    {key[:8]}...  {fact}")

    (vectors,) = conn.execute(
        "SELECT COUNT(*) FROM store_vectors WHERE prefix = %s", [".".join(namespace("jana"))]
    ).fetchone()
    print(f"  table store_vectors - {vectors} vectors, one per fact")

    print("  table checkpoints - short-term:")
    for thread_id, count in conn.execute(
        "SELECT thread_id, COUNT(*) FROM checkpoints WHERE thread_id = ANY(%s) "
        "GROUP BY thread_id ORDER BY thread_id",
        [THREADS],
    ):
        print(f"    thread {thread_id!r}: {count} checkpoints")

print(
    "\nTakeaway: one database, two kinds of memory, and both survive a restart. "
    "A new thread starts empty, but the facts follow the user into every thread."
)
