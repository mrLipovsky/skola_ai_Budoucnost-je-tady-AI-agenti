"""Limits - stop an agent that does not stop by itself.

The agent loops: model -> tool -> model -> tool ... It stops only when the
model answers without a tool call. If a tool never gives the model what it
waits for, the loop goes on. create_agent's own safety net is
recursion_limit=9999 graph steps - hours on a local model, money on a cloud one.

    ModelCallLimitMiddleware   counts model calls. Over the limit -> the agent
                               ends with a short message.
    ToolCallLimitMiddleware    counts tool calls (all tools, or one tool). Over
                               the limit -> the model gets "do not call it
                               again" instead of a result, and must answer.

Both count per run (one invoke) and per thread (a whole conversation - needs
a checkpointer).

    uv run 2_limits.py
"""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError

from model import llm, title

SYSTEM_PROMPT = (
    "You are a CI assistant. Use the tools. Do not ask, just call them. "
    "Answer in one short sentence."
)

QUESTION = (
    "Build 42 is running. Keep checking its status until it is FINISHED, "
    "then tell me the result. Do not stop before it is finished."
)

checks = 0


@tool
def get_build_status(build_id: int) -> str:
    """Get the status of a CI build."""
    global checks
    checks += 1
    print(f"   check #{checks}: get_build_status({build_id}) -> RUNNING")
    return "RUNNING - not finished yet. Check again."  # this build never finishes


def run(agent, **kwargs) -> None:
    global checks
    checks = 0
    result = agent.invoke({"messages": [{"role": "user", "content": QUESTION}]}, **kwargs)
    for message in result["messages"]:
        if message.type == "tool" and message.status == "error":
            print(f"   blocked: the model got '{message.text}'")
    print(f"AGENT: {result['messages'][-1].text}")


# --- 1. No middleware: only the recursion limit stops it --------------------------
title("1) No middleware - a small recursion_limit is the only brake")

agent = create_agent(model=llm, tools=[get_build_status], system_prompt=SYSTEM_PROMPT)
try:
    run(agent, config={"recursion_limit": 10})  # the default is 9999
except GraphRecursionError:
    print("CRASH: GraphRecursionError - no answer at all, the run is lost")

# --- 2. ModelCallLimitMiddleware ------------------------------------------------
title("2) ModelCallLimitMiddleware(run_limit=4) - the agent ends cleanly")

agent = create_agent(
    model=llm,
    tools=[get_build_status],
    system_prompt=SYSTEM_PROMPT,
    middleware=[ModelCallLimitMiddleware(run_limit=4, exit_behavior="end")],
)
run(agent)

# --- 3. ToolCallLimitMiddleware -------------------------------------------------
title("3) ToolCallLimitMiddleware(tool_name=..., run_limit=3) - the model must answer")

agent = create_agent(
    model=llm,
    tools=[get_build_status],
    system_prompt=SYSTEM_PROMPT,
    middleware=[ToolCallLimitMiddleware(tool_name="get_build_status", run_limit=3)],
)
run(agent)

# --- 4. A budget for a whole conversation ----------------------------------------
title("4) ModelCallLimitMiddleware(thread_limit=3) - a budget per conversation")

agent = create_agent(
    model=llm,
    tools=[],
    system_prompt="Answer in one short sentence.",
    checkpointer=InMemorySaver(),  # the thread count lives in the saved state
    middleware=[ModelCallLimitMiddleware(thread_limit=3)],
)
chat = {"configurable": {"thread_id": "jana"}}

for question in [
    "What is CI?",
    "What is a build?",
    "What is a flaky test?",
    "What is a merge queue?",
]:
    print(f"\nYOU:   {question}")
    result = agent.invoke({"messages": [{"role": "user", "content": question}]}, config=chat)
    print(f"AGENT: {result['messages'][-1].text}")

print(
    "\nTakeaway: always set a limit. ModelCallLimit caps cost and time - the user "
    "gets a stop message. ToolCallLimit is softer - the model hears 'stop "
    "calling it' and writes a real answer with what it has."
)
