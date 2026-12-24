"""Chat with an agent that remembers.

    uv run chat.py                    # InMemorySaver - gone when you quit
    uv run chat.py --saver sqlite     # memory.sqlite - quit, start again, it remembers
    uv run chat.py --saver postgres   # Postgres on localhost:5436 (docker compose up -d)

    /thread <name>   switch to another conversation (a new name = an empty one)
    /history         show what the checkpointer saved for this thread
    /forget          delete this thread from the checkpointer
    empty line       quit
"""

import argparse
import os
from contextlib import ExitStack

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver

load_dotenv()

POSTGRES_URL = os.environ.get(
    "POSTGRES_URL", "postgresql://postgres:Heslo_1234@localhost:5436/memory"
)

parser = argparse.ArgumentParser()
parser.add_argument("--saver", choices=["memory", "sqlite", "postgres"], default="memory")
args = parser.parse_args()

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)


def open_checkpointer(kind: str, stack: ExitStack):
    # the only part that changes between the three - the agent code stays the same
    if kind == "sqlite":
        return stack.enter_context(SqliteSaver.from_conn_string("memory.sqlite"))
    if kind == "postgres":
        saver = stack.enter_context(PostgresSaver.from_conn_string(POSTGRES_URL))
        saver.setup()  # creates the tables on the first run
        return saver
    return InMemorySaver()


with ExitStack() as stack:
    checkpointer = open_checkpointer(args.saver, stack)
    agent = create_agent(
        model=llm,
        tools=[],
        system_prompt="You are a friendly personal assistant. Answer in 1-3 short sentences.",
        checkpointer=checkpointer,  # memory: the whole chat, per thread_id
    )

    thread_id = "main"
    print(__doc__)
    print(f"checkpointer: {type(checkpointer).__name__}")

    while True:
        text = input(f"\n[{thread_id}] YOU: ").strip()
        if not text:
            break

        if text.startswith("/thread"):
            thread_id = text.removeprefix("/thread").strip() or "main"
            continue

        config = {"configurable": {"thread_id": thread_id}}

        if text == "/history":
            for message in agent.get_state(config).values.get("messages", []):
                print(f"  {message.type:<6} {message.text[:70]}")
            continue

        if text == "/forget":
            checkpointer.delete_thread(thread_id)
            print(f"  thread {thread_id!r} deleted")
            continue

        # we send ONLY the new message - the checkpointer adds the history
        result = agent.invoke({"messages": [{"role": "user", "content": text}]}, config=config)
        print(f"AGENT: {result['messages'][-1].text}")
