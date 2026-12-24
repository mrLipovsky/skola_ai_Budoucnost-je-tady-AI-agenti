"""ToolRuntime - everything a tool can see besides its arguments.

    runtime.context         the context from invoke(context=...)          (1_context.py)
    runtime.config          the run config from invoke(config=...): tags, metadata, ...
    runtime.state           the agent state: the messages so far
    runtime.tool_call_id    the id of this tool call
    runtime.tools           all tools of the agent
    runtime.execution_info  the ids of this run: run_id, thread_id, the attempt number
    runtime.store           the long-term store, None without store=      (lesson 16)
    runtime.server_info     the caller on LangGraph Server, None when you run it yourself
    runtime.stream_writer   sends progress out           -> stream_mode="custom"
    runtime.emit_output_delta(...)  sends a part of the result out -> stream_mode="tools"

The last two only show up when you call agent.stream() with their stream_mode.
With agent.invoke() they do nothing, and the user waits in silence.
"tools" streams live only next to "custom" or "messages" (see part 3).

    uv run 3_tool_runtime.py
"""

import os
import time
import uuid
from dataclasses import dataclass

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.tools import ToolRuntime, tool
from langchain_openai import ChatOpenAI

load_dotenv()

# three warehouses, each one is a slow system to ask
WAREHOUSES = {
    "Brno": {"bike helmet": 4, "tent": 2},
    "Praha": {"bike helmet": 7},
    "Ostrava": {"bike helmet": 1, "tent": 5},
}

SHOW_RUNTIME = True  # part 1 prints the runtime, parts 2 and 3 only stream


@dataclass
class Context:
    user_id: str


def show(runtime: ToolRuntime) -> None:
    """Print every field of the runtime, grouped by who fills it in."""
    info = runtime.execution_info
    print("    the tool sees:")
    # from your app
    print(f"      context        = {runtime.context}")
    print(f"      config         = tags {runtime.config.get('tags')}")  # give it to a model call in the tool: one trace
    # from the agent
    print(f"      state          = {len(runtime.state['messages'])} messages so far")
    print(f"      tool_call_id   = {runtime.tool_call_id}")  # a tool that returns a Command needs it
    print(f"      tools          = {[t.name for t in runtime.tools]}")  # a tool can list or call the other tools
    # from LangGraph, the engine under create_agent
    print(f"      execution_info = run_id {info.run_id}")  # one id for all the log lines of one request
    print(f"                       thread_id {info.thread_id}")  # None without a checkpointer (lesson 15)
    print(f"                       node_attempt {info.node_attempt}")  # 2, 3, ... when a retry runs the tool again
    print(f"      store          = {runtime.store}")  # None without store= (lesson 16)
    print(f"      server_info    = {runtime.server_info}")  # set only when the agent runs on LangGraph Server


@tool
def check_stock(product: str, runtime: ToolRuntime[Context]) -> str:
    """Count the pieces of a product in stock in all warehouses.

    Args:
        product: the product name, for example "bike helmet".
    """
    if SHOW_RUNTIME:
        show(runtime)

    total = 0
    for city, stock in WAREHOUSES.items():
        runtime.stream_writer(f"asking the warehouse in {city} ...")
        time.sleep(1)  # a slow warehouse system
        pieces = stock.get(product.lower(), 0)
        runtime.emit_output_delta({"warehouse": city, "pieces": pieces})
        total += pieces
    runtime.stream_writer(f"done - {total} pieces")
    return f"{total} pieces of {product} in stock"


# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

agent = create_agent(
    model=llm,
    tools=[check_stock],
    system_prompt=(
        "You are a shop assistant. Answer in one short sentence. "
        "For questions about stock, call the check_stock tool. Do not ask, just call it."
    ),
    context_schema=Context,
)

QUESTION = {"messages": [{"role": "user", "content": "How many bike helmets do you have?"}]}
JANA = Context(user_id="jana")


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def show_update(at: str, chunk: dict) -> None:
    """Print one finished agent step from stream_mode="updates"."""
    for step, update in chunk.items():
        for message in update.get("messages", []):
            if getattr(message, "tool_calls", None):
                print(f"  {at}  {step}: call {message.tool_calls[0]['name']}({message.tool_calls[0]['args']})")
            else:
                print(f"  {at}  {step}: {message.text}")


# --- 1. invoke: the tool sees the runtime, the progress goes nowhere ------------
title("1) agent.invoke() - the tool sees the runtime, but nobody sees the progress")

start = time.perf_counter()
result = agent.invoke(
    QUESTION,
    context=JANA,  # for your code: the tools and the middleware read it
    config={"run_id": uuid.uuid4(), "tags": ["web-shop"]},  # for LangChain: ids, tracing, limits
)
print(f"AGENT: {result['messages'][-1].text}")
print(f"  ({time.perf_counter() - start:.1f} s of silence for the user)")
SHOW_RUNTIME = False

# --- 2. stream "custom": the progress arrives while the tool works --------------
title('2) agent.stream(stream_mode=["updates", "custom"]) - progress while the tool works')

start = time.perf_counter()
for mode, chunk in agent.stream(QUESTION, context=JANA, stream_mode=["updates", "custom"]):
    at = f"{time.perf_counter() - start:4.1f} s"
    if mode == "custom":  # whatever the tool gave to stream_writer
        print(f"  {at}  progress: {chunk}")
    else:  # mode == "updates": one agent step finished
        show_update(at, chunk)

# --- 3. stream "tools": every tool call gets its own events ---------------------
title('3) agent.stream(stream_mode=["updates", "custom", "tools"]) - start, parts and end of a tool call')

# "tools" without "custom" (or "messages") in the list arrives only after the tool
# ends - LangGraph 1.2.17 streams live only for those two modes. So "custom" stays in.
start = time.perf_counter()
for mode, chunk in agent.stream(QUESTION, context=JANA, stream_mode=["updates", "custom", "tools"]):
    at = f"{time.perf_counter() - start:4.1f} s"
    if mode == "updates":
        show_update(at, chunk)
        continue
    if mode == "custom":
        print(f"  {at}  progress: {chunk}")
        continue
    # mode == "tools": LangGraph sends started and finished, the tool sends the parts
    call = chunk["tool_call_id"]
    if chunk["event"] == "tool-started":
        print(f"  {at}  [{call}] started  {chunk['tool_name']}({chunk['input']})")
    elif chunk["event"] == "tool-output-delta":  # whatever the tool gave to emit_output_delta
        print(f"  {at}  [{call}] part     {chunk['delta']}")
    elif chunk["event"] == "tool-finished":
        print(f"  {at}  [{call}] finished {chunk['output'].content}")
    else:  # "tool-error"
        print(f"  {at}  [{call}] error    {chunk}")

print(
    "\nTakeaway: a tool gets the whole runtime by asking for it. The context and the "
    "config come from your app, the state and the tools from the agent, the ids from "
    "LangGraph. stream_writer sends free text on one channel for everything. "
    "emit_output_delta sends parts that carry the id of their tool call, so a UI can "
    "show each tool call apart, also when the model calls two tools at once."
)
