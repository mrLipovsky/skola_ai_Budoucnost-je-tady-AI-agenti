"""Context editing - clear old tool results before they reach the model.

Tool results are often big: a log file, a web page, a SQL result. The agent
sends ALL of them to the model on every call, also the ones from long ago.

ContextEditingMiddleware runs AROUND every model call (wrap_model_call). When
the messages are over a token limit, it puts "[cleared]" in place of old tool
results - in a COPY that goes to the model. The saved state keeps everything.

SummarizationMiddleware (lesson 15, 4_summarize.py) is the other way to keep
the context small. It runs in before_model and REWRITES the saved state.

    uv run 4_context.py
"""

import random

from langchain.agents import create_agent
from langchain.agents.middleware import ClearToolUsesEdit, ContextEditingMiddleware, wrap_model_call
from langchain.tools import tool
from langchain_core.messages.utils import count_tokens_approximately
from langgraph.checkpoint.memory import InMemorySaver

from model import llm, title

SYSTEM_PROMPT = (
    "You are an SRE assistant. Use the tools. Do not ask, just call them. "
    "Answer in one short sentence."
)

ERRORS_PER_DAY = {"monday": 3, "tuesday": 7, "wednesday": 1}


@tool
def read_log(day: str) -> str:
    """Read the full log file of the orders API for one day of this week, for example monday."""
    day = day.lower()
    rng = random.Random(day)  # the same log for the same day, every run
    lines = [
        f"08:{minute:02d}:{rng.randint(0, 59):02d} INFO  orders-api GET /orders/{rng.randint(1000, 9999)} 200 {rng.randint(5, 90)}ms"
        for minute in range(60)
        for _ in range(2)
    ]
    for _ in range(ERRORS_PER_DAY.get(day, 0)):
        lines[rng.randrange(len(lines))] = "08:31:07 ERROR orders-api GET /orders/4242 500 db timeout"
    errors = sum("ERROR" in line for line in lines)
    lines.append(f"--- end of {day} log: {errors} ERROR lines, {len(lines) - errors} INFO lines ---")
    return "\n".join(lines)


@wrap_model_call
def what_the_model_sees(request, handler):
    # registered AFTER ContextEditingMiddleware, so it is the inner layer:
    # it sees the request exactly as the model will get it
    results = [
        "[cleared]" if message.text == "[cleared]" else f"{len(message.text)} chars"
        for message in request.messages
        if message.type == "tool"
    ]
    tokens = count_tokens_approximately(request.messages)
    print(f"   model sees ~{tokens:>5} tokens, tool results: {results}")
    return handler(request)


agent = create_agent(
    model=llm,
    tools=[read_log],
    system_prompt=SYSTEM_PROMPT,
    checkpointer=InMemorySaver(),
    middleware=[
        ContextEditingMiddleware(
            edits=[
                ClearToolUsesEdit(
                    trigger=2_000,  # over ~2000 tokens ... (the default is 100_000)
                    keep=1,  # ... clear all tool results but the newest one
                )
            ]
        ),
        what_the_model_sees,
    ],
)
config = {"configurable": {"thread_id": "sre"}}

# --- 1. Four questions in one thread -----------------------------------------------
title("1) Each log is ~1600 tokens. Watch the old ones turn into [cleared]")

for question in [
    "How many ERROR lines are in Monday's log?",
    "And in Tuesday's log?",
    "And in Wednesday's log?",
    "Which of the three days had the most errors?",
]:
    print(f"\nYOU:   {question}")
    result = agent.invoke({"messages": [{"role": "user", "content": question}]}, config=config)
    print(f"AGENT: {result['messages'][-1].text}")

# --- 2. The saved state ------------------------------------------------------------
title("2) The checkpointer still holds every log in full")

saved = agent.get_state(config).values["messages"]
for message in saved:
    if message.type == "tool":
        print(f"  tool result: {len(message.text)} chars")
print(f"  ~{count_tokens_approximately(saved)} tokens saved in total")

print(
    "\nTakeaway: the raw logs are gone from the model's view, but its own answers "
    "('Monday had 3 errors') stay. So the last question still works. Clearing "
    "is free - no extra model call. Summarizing costs a model call, but keeps "
    "more."
)
