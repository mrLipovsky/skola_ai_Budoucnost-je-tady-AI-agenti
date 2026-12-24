"""Short-term memory in Postgres - one memory for many app workers.

In production you run several copies of the app (pods, workers). The next
message of a chat can land on any of them, so all of them must read the same
memory. A SQLite file cannot do that. A Postgres server can.

Here two PostgresSaver connections play two app workers. Worker A gets the
first message, worker B gets the second - and B knows what A heard.

    docker --context podman compose up -d   # Postgres on localhost:5436
    uv run 3_postgres.py
"""

import os

import psycopg
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres import PostgresSaver

load_dotenv()

POSTGRES_URL = os.environ.get(
    "POSTGRES_URL", "postgresql://postgres:Heslo_1234@localhost:5436/memory"
)

SYSTEM_PROMPT = (
    "You are a friendly personal assistant. Answer in one short sentence. "
    "If you do not know something about the user, say so. Never guess."
)

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def ask(agent, text: str, config: dict) -> None:
    print(f"\nYOU:   {text}")
    result = agent.invoke({"messages": [{"role": "user", "content": text}]}, config=config)
    print(f"AGENT: {result['messages'][-1].text}")


def app_worker(checkpointer):
    # one copy of the app - the agent code is the same as in 1_in_memory.py
    return create_agent(
        model=llm, tools=[], system_prompt=SYSTEM_PROMPT, checkpointer=checkpointer
    )


jana = {"configurable": {"thread_id": "jana"}}

# two connections = two app workers (in real life: two pods on two machines)
with (
    PostgresSaver.from_conn_string(POSTGRES_URL) as saver_a,
    PostgresSaver.from_conn_string(POSTGRES_URL) as saver_b,
):
    # creates the tables. Unlike SqliteSaver, PostgresSaver does NOT do this by
    # itself. Safe to call on every start - it only adds what is missing.
    saver_a.setup()
    saver_a.delete_thread("jana")  # every run starts with an empty thread

    worker_a = app_worker(saver_a)
    worker_b = app_worker(saver_b)

    # --- 1. Worker A gets the first message ----------------------------------
    title("1) Worker A gets the first message")
    ask(worker_a, "Hi! I am Jana, I live in Brno and I have a dog called Rex.", jana)

    # --- 2. Worker B gets the next one ----------------------------------------
    title("2) Worker B gets the next message - and knows what A heard")
    ask(worker_b, "What is my name, and what is my dog called?", jana)

    # --- 3. Look inside Postgres ----------------------------------------------
    title("3) What is inside Postgres")
    with psycopg.connect(POSTGRES_URL) as conn:
        for table in ["checkpoints", "checkpoint_blobs", "checkpoint_writes"]:
            (count,) = conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE thread_id = %s", ["jana"]
            ).fetchone()
            print(f"  {table:<18} {count:>3} rows for thread 'jana'")

    # --- 4. Forget me ----------------------------------------------------------
    title("4) delete_thread('jana') - the user asked us to forget them")
    saver_a.delete_thread("jana")
    ask(worker_b, "What is my name, and what is my dog called?", jana)

print(
    "\nTakeaway: the agent code did not change. Postgres gives every worker the "
    "same memory, and delete_thread() removes a whole conversation in one call."
)
