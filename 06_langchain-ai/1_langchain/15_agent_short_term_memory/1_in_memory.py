"""Agent memory - short-term memory with InMemorySaver.

The model has no memory. Every invoke starts from the messages you send.
A checkpointer saves the agent state (the whole message list) after every
step, under a thread_id. Send the same thread_id again and the agent
continues the same conversation.

    uv run 1_in_memory.py   # the 5 steps below
    uv run chat.py          # chat yourself
"""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()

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


def ask(agent, text: str, config: dict | None = None) -> None:
    # we send ONLY the new message - with a checkpointer, the history is added for us
    print(f"\nYOU:   {text}")
    result = agent.invoke({"messages": [{"role": "user", "content": text}]}, config=config)
    print(f"AGENT: {result['messages'][-1].text}")


# --- 1. No checkpointer = no memory -----------------------------------------
title("1) No checkpointer - every invoke is a brand new conversation")

agent = create_agent(model=llm, tools=[], system_prompt=SYSTEM_PROMPT)

ask(agent, "Hi! I am Jana, I live in Brno and I have a dog called Rex.")
ask(agent, "What is my name, and what is my dog called?")

# --- 2. InMemorySaver + thread_id = memory ----------------------------------
title("2) InMemorySaver + thread_id - the agent remembers")

checkpointer = InMemorySaver()  # keeps every thread in a Python dict, in RAM
agent = create_agent(
    model=llm,
    tools=[],
    system_prompt=SYSTEM_PROMPT,
    checkpointer=checkpointer,
)

# thread_id = one conversation. Use a user id, a chat id, a ticket number ...
jana = {"configurable": {"thread_id": "jana"}}

ask(agent, "Hi! I am Jana, I live in Brno and I have a dog called Rex.", jana)
ask(agent, "What is my name, and what is my dog called?", jana)

# --- 3. Threads never mix ----------------------------------------------------
title("3) Another thread_id is another conversation - and Jana's is still there")

petr = {"configurable": {"thread_id": "petr"}}

ask(agent, "What is my name, and what is my dog called?", petr)
ask(agent, "Which city do I live in?", jana)

# --- 4. Look inside the memory -----------------------------------------------
title("4) What the checkpointer saved for thread 'jana'")

state = agent.get_state(jana)
for message in state.values["messages"]:
    print(f"  {message.type:<6} {message.text[:70]}")

# a checkpoint after every graph step. With no tools, 3 per invoke:
# the input, the user message added, the model answer added.
history = list(agent.get_state_history(jana))
print(f"\n  {len(state.values['messages'])} messages, {len(history)} checkpoints")

# --- 5. In memory means in RAM -----------------------------------------------
title("5) A new InMemorySaver (= the app restarted) - the memory is gone")

restarted = create_agent(
    model=llm,
    tools=[],
    system_prompt=SYSTEM_PROMPT,
    checkpointer=InMemorySaver(),
)

ask(restarted, "What is my name, and what is my dog called?", jana)

print(
    "\nTakeaway: memory = the message list, saved per thread_id by a checkpointer. "
    "InMemorySaver dies with the process. For a real app, swap it for "
    "SqliteSaver (2_sqlite.py) or PostgresSaver (3_postgres.py) - the agent "
    "code stays the same."
)
