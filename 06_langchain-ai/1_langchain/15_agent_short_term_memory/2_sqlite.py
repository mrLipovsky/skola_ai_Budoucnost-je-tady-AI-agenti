"""Short-term memory in SQLite - it survives a restart.

Same agent as 1_in_memory.py. Only the checkpointer changes: SqliteSaver
writes every checkpoint into a file (memory.sqlite). Run this script twice.
Run 1 tells the agent who you are. Run 2 is a new process (= the app
restarted), and the agent still knows.

    uv run 2_sqlite.py            # run it 2 times
    uv run 2_sqlite.py --forget   # delete the thread, start again
"""

import os
import sqlite3
import sys

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver

load_dotenv()

DB_FILE = "memory.sqlite"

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


jana = {"configurable": {"thread_id": "jana"}}

# from_conn_string opens the file (and creates it), and closes it at the end of `with`
with SqliteSaver.from_conn_string(DB_FILE) as checkpointer:
    agent = create_agent(
        model=llm,
        tools=[],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,  # the only line that differs from 1_in_memory.py
    )

    if "--forget" in sys.argv:
        checkpointer.delete_thread("jana")  # every checkpoint of the thread is gone
        print("Thread 'jana' deleted. Run the script again to start over.")
        sys.exit()

    saved = agent.get_state(jana).values.get("messages", [])

    if not saved:
        title("Run 1 - the file is empty. Tell the agent who you are")
        ask(agent, "Hi! I am Jana, I live in Brno and I have a dog called Rex.", jana)
        print("\nNow stop here and run the script again:  uv run 2_sqlite.py")
    else:
        title(f"Run 2+ - a new process, and the file already holds {len(saved)} messages")
        ask(agent, "What is my name, and what is my dog called?", jana)

# --- look inside the file with plain sqlite3 - no LangChain needed --------------
title(f"What is inside {DB_FILE}")

with sqlite3.connect(DB_FILE) as db:
    tables = [name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    print(f"  tables: {', '.join(tables)}")
    for thread_id, count in db.execute(
        "SELECT thread_id, COUNT(*) FROM checkpoints GROUP BY thread_id"
    ):
        print(f"  thread {thread_id!r}: {count} checkpoints")

print(
    "\nTakeaway: one changed line, and the memory survives a restart. "
    "But a file lives on ONE machine - two app servers cannot share it. "
    "For that, see 3_postgres.py."
)
