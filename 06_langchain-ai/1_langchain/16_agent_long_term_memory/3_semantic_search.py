"""Semantic search - only the memories that matter go into the prompt.

2_agent_remembers.py puts ALL facts of the user into every prompt. With 4
facts that is fine. With 500 facts it is slow and expensive, and the model
gets lost in them.

Give the store an embedding index, and search(query=...) returns the facts
closest in MEANING to the question - "cook" finds "vegetarian", although no
word is the same. The relevant_memories middleware (memory_tools.py) puts
only the best 3 into the prompt.

    uv run 3_semantic_search.py
"""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.store.memory import InMemoryStore

from embeddings import INDEX
from memory_tools import Context, namespace, relevant_memories, remember

load_dotenv()

# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

# the only new line: index= . put() now also stores a vector for the "fact" field
store = InMemoryStore(index=INDEX)

FACTS = [
    "lives in Brno",
    "has a dog called Rex",
    "is vegetarian",
    "is allergic to peanuts",
    "works as a nurse, mostly on night shifts",
    "is learning Portuguese",
    "flies to Lisbon next week for 5 days",
    "her brother Tomas looks after Rex when she travels",
    "plays volleyball on Tuesdays",
    "prefers short answers",
]

QUESTIONS = [
    "Who looks after my dog while I am away?",
    "Which phrases should I practise before my trip?",
    "What should I cook tonight?",
]


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


# --- 1. Fill the store - 10 facts about Jana ------------------------------------
title(f"1) {len(FACTS)} facts about Jana, written straight into the store")

for number, fact in enumerate(FACTS):
    store.put(namespace("jana"), f"fact-{number}", {"fact": fact})
print(f"  {len(FACTS)} facts, each one embedded into a vector of {INDEX['dims']} numbers")

# --- 2. Search by meaning --------------------------------------------------------
title("2) search(query=...) - the 3 closest facts, with their similarity score")

for question in QUESTIONS:
    print(f"\n  {question}")
    for item in store.search(namespace("jana"), query=question, limit=3):
        print(f"    {item.score:.2f}  {item.value['fact']}")

# --- 3. The agent gets only those 3 ----------------------------------------------
title("3) The agent - relevant_memories puts only the best 3 facts into the prompt")

# no checkpointer: every question is a new conversation. The store is enough.
agent = create_agent(
    model=llm,
    tools=[remember],
    middleware=[relevant_memories],
    context_schema=Context,
    store=store,
)

for question in QUESTIONS:
    print(f"\nYOU:   {question}")
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        context=Context(user_id="jana"),
    )
    print(f"AGENT: {result['messages'][-1].text}")

# --- 4. The catch: close in meaning is not the same as important ----------------
title("4) The catch - all 10 facts for 'What should I cook tonight?'")

ranked = store.search(namespace("jana"), query=QUESTIONS[-1], limit=len(FACTS))
for rank, item in enumerate(ranked, start=1):
    in_prompt = "-> in the prompt" if rank <= 3 else ""
    print(f"  {rank:>2}  {item.score:>5.2f}  {item.value['fact']:<52}{in_prompt}".rstrip())

print(
    f"\nTakeaway: {len(FACTS)} facts in the store, 3 in each prompt - the prompt "
    "stays small however many facts the user collects. But search finds facts "
    "that SOUND close to the question, not facts that MATTER. 'is allergic to "
    "peanuts' did not make the top 3 for a cooking question. Facts that must "
    "never be missed go into every prompt (see the README)."
)
