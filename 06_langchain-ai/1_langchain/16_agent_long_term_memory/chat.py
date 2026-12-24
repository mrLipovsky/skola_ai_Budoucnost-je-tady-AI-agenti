"""Chat with an agent that has both kinds of memory.

    uv run chat.py              # in RAM - gone when you quit
    uv run chat.py --postgres   # Postgres on localhost:5436 - quit, start again, it remembers

    /user <name>     switch the person      (long-term: another namespace)
    /thread <name>   switch the chat        (short-term: another thread)
    /memories        show what the store holds for this user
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
from langgraph.store.memory import InMemoryStore
from langgraph.store.postgres import PostgresStore

from embeddings import INDEX
from memory_tools import Context, all_memories, namespace, remember

load_dotenv()

POSTGRES_URL = os.environ.get(
    "POSTGRES_URL", "postgresql://postgres:Heslo_1234@localhost:5436/memory"
)

parser = argparse.ArgumentParser()
parser.add_argument("--postgres", action="store_true")
args = parser.parse_args()

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

with ExitStack() as stack:
    if args.postgres:
        checkpointer = stack.enter_context(PostgresSaver.from_conn_string(POSTGRES_URL))
        store = stack.enter_context(PostgresStore.from_conn_string(POSTGRES_URL, index=INDEX))
        checkpointer.setup()
        store.setup()
    else:
        checkpointer = InMemorySaver()
        store = InMemoryStore(index=INDEX)

    agent = create_agent(
        model=llm,
        tools=[remember],
        middleware=[all_memories],  # a chat has few facts - all of them fit the prompt
        context_schema=Context,
        checkpointer=checkpointer,
        store=store,
    )

    user_id, thread = "jana", "main"
    print(__doc__)
    print(f"memory: {type(checkpointer).__name__} + {type(store).__name__}")

    while True:
        text = input(f"\n[{user_id} / {thread}] YOU: ").strip()
        if not text:
            break

        if text.startswith("/user"):
            user_id = text.removeprefix("/user").strip() or "jana"
            continue

        if text.startswith("/thread"):
            thread = text.removeprefix("/thread").strip() or "main"
            continue

        if text == "/memories":
            for item in store.search(namespace(user_id), limit=100):
                print(f"  {item.value['fact']}")
            continue

        # a thread_id is global, not per user. Without the user id in it, Jana's
        # "main" and Petr's "main" would be ONE conversation.
        config = {"configurable": {"thread_id": f"{user_id}-{thread}"}}
        result = agent.invoke(
            {"messages": [{"role": "user", "content": text}]},
            config=config,
            context=Context(user_id=user_id),
        )
        print(f"AGENT: {result['messages'][-1].text}")
