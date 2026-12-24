"""Short-term memory grows - SummarizationMiddleware keeps it small.

The checkpointer saves every message, and the agent sends the WHOLE thread to
the model on every turn. A long chat = many tokens = slow, expensive, and one
day it does not fit the context window.

SummarizationMiddleware runs before every model call. When the thread is too
long, it asks a model to summarize the old messages. Then it deletes them from
the saved state and puts ONE summary message in their place. The newest
messages stay as they are.

    uv run 4_summarize.py
"""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()

SYSTEM_PROMPT = (
    "You are a friendly personal assistant. Answer in one short sentence. "
    "If you do not know something about the user, say so. Never guess."
)

# the default prompt is written for coding agents (files, next steps ...).
# A personal assistant needs the facts about the user. {messages} is required.
SUMMARY_PROMPT = """Summarize the conversation below as a short bullet list.
Keep every fact about the user: names, places, people, pets, dates and plans.
Leave out greetings and small talk. Reply with the bullet list only.

<messages>
{messages}
</messages>"""

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


agent = create_agent(
    model=llm,
    tools=[],
    system_prompt=SYSTEM_PROMPT,
    checkpointer=InMemorySaver(),
    middleware=[
        SummarizationMiddleware(
            model=llm,  # the summarizer - a smaller, cheaper model is fine here
            trigger=("messages", 8),  # when the thread has 8 messages or more ...
            keep=("messages", 4),  # ... summarize all but the newest 4
            summary_prompt=SUMMARY_PROMPT,
        )
    ],
)

jana = {"configurable": {"thread_id": "jana"}}

turns = [
    "Hi! I am Jana, I live in Brno and I have a dog called Rex.",
    "I work as a nurse, mostly on night shifts.",
    "Next week I fly to Lisbon for 5 days.",
    "I am learning Portuguese, but only for 2 months now.",
    "While I am away, Rex stays with my brother Tomas.",
    "Do you think 5 days is enough to see Lisbon?",
    "What is my dog called, and who looks after him next week?",
]

# --- 1. Chat, and watch the size of the saved thread ---------------------------
title("1) 7 turns - watch the number of saved messages")

for text in turns:
    print(f"\nYOU:   {text}")
    result = agent.invoke({"messages": [{"role": "user", "content": text}]}, config=jana)
    print(f"AGENT: {result['messages'][-1].text}")

    saved = agent.get_state(jana).values["messages"]
    summaries = sum(m.additional_kwargs.get("lc_source") == "summarization" for m in saved)
    print(f"       -> saved: {len(saved)} messages" + (" (1 is a summary)" if summaries else ""))

# --- 2. Look at what is saved now ------------------------------------------------
title("2) What the checkpointer holds at the end")

for message in agent.get_state(jana).values["messages"]:
    if message.additional_kwargs.get("lc_source") == "summarization":
        print("  SUMMARY:")
        for line in message.text.splitlines():
            if line.strip():
                print(f"    {line}")
    else:
        print(f"  {message.type:<6} {message.text[:70]}")

print(
    "\nTakeaway: without the middleware this thread would hold 14 messages, and "
    "it would grow forever. With it, the size stays small - and the facts from "
    "turn 1 still reach the model, inside the summary."
)
