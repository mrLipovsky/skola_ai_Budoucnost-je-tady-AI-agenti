"""Long-term memory in an agent - facts that outlive the conversation.

Short-term memory (lesson 15) = the messages of one thread. Start a new thread
and the agent knows nothing. Long-term memory = a store with facts per user.
Every thread of that user can read them.

    WRITE  the remember tool saves a fact into the store   (memory_tools.py)
    READ   the all_memories middleware puts the facts
           into the system prompt before every model call  (memory_tools.py)

    uv run 2_agent_remembers.py
"""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from memory_tools import Context, all_memories, namespace, remember

load_dotenv()

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

store = InMemoryStore()  # long-term: facts per user, for every thread
checkpointer = InMemorySaver()  # short-term: the messages of each thread (lesson 15)

agent = create_agent(
    model=llm,
    tools=[remember],  # WRITE
    middleware=[all_memories],  # READ - it also sets the system prompt
    context_schema=Context,  # what you pass as context= on every call
    checkpointer=checkpointer,
    store=store,
)


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def ask(text: str, user_id: str, thread_id: str) -> None:
    config = {"configurable": {"thread_id": thread_id}}
    before = len(agent.get_state(config).values.get("messages", []))

    print(f"\n[{user_id} / {thread_id}] YOU: {text}")
    result = agent.invoke(
        {"messages": [{"role": "user", "content": text}]},
        config=config,  # thread_id -> which conversation (short-term)
        context=Context(user_id=user_id),  # user_id -> whose facts (long-term)
    )
    for message in result["messages"][before:]:  # only the messages of this turn
        for call in getattr(message, "tool_calls", []):
            print(f"    tool call -> {call['name']}({call['args']})")
    print(f"AGENT: {result['messages'][-1].text}")


# --- 1. Monday: Jana tells the agent about herself ------------------------------
title("1) Monday - Jana tells the agent about herself")

ask("Hi! I am Jana. I live in Brno, I have a dog called Rex, and I am vegetarian.",
    user_id="jana", thread_id="monday")

# --- 2. Look inside the store ---------------------------------------------------
title("2) What the agent saved in the store, namespace ('memories', 'jana')")

for item in store.search(namespace("jana")):
    print(f"  {item.value['fact']}")

# --- 3. Friday: a new thread - the short-term memory is empty -------------------
title("3) Friday - a NEW thread. No messages from Monday, but the facts are there")

ask("Suggest a dinner for me tonight.", user_id="jana", thread_id="friday")
ask("What is my dog called?", user_id="jana", thread_id="friday")

friday = agent.get_state({"configurable": {"thread_id": "friday"}})
print(f"\n  thread 'friday' holds {len(friday.values['messages'])} messages - none from Monday")

# --- 4. Another user: another namespace -----------------------------------------
title("4) Petr - another user, another namespace, nothing to read")

ask("What is my dog called?", user_id="petr", thread_id="petr-1")

print(
    "\nTakeaway: thread_id picks the conversation, user_id picks the facts. "
    "A new thread starts empty, but the store follows the user everywhere."
)
