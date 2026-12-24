"""How middleware works - 6 hooks, and the order in which they run.

create_agent runs a loop: model -> tools -> model -> ... -> answer.
A middleware plugs into that loop at fixed points:

    before_agent      once, when invoke() starts
    before_model      before every model call
    wrap_model_call   AROUND every model call - you call handler() yourself
    after_model       after every model call
    wrap_tool_call    AROUND every tool call - you call handler() yourself
    after_agent       once, at the end

Every hook gets the runtime from lesson 14, but not the same type:

    before_* / after_*   runtime: Runtime            context, store, stream_writer, ids
    wrap_model_call      request.runtime: Runtime
    wrap_tool_call       request.runtime: ToolRuntime   the same object the tool gets

Part 1 registers two tracers, "outer" and "inner", and prints every hook call.
Part 2 writes hooks as plain functions with decorators. One of them stops the
agent before the model runs - like an ASP.NET Core middleware that returns 403
and never calls next().

    uv run 1_how_it_works.py
"""

import time

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelRequest,
    Runtime,
    ToolCallRequest,
    before_model,
    wrap_model_call,
)
from langchain.messages import AIMessage
from langchain.tools import tool

from model import llm, title

SYSTEM_PROMPT = (
    "You are a weather assistant. Answer in one short sentence. "
    "Use the tools. Do not ask, just call them."
)


@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city."""
    print(f"        TOOL get_weather(city={city!r}) runs")
    return f"{city}: 18 °C, light rain"


def said(response) -> str:
    """What the model returned: a tool call or an answer."""
    message = response.result[-1]
    if message.tool_calls:
        return "calls " + ", ".join(call["name"] for call in message.tool_calls)
    return "answers"


class Tracer(AgentMiddleware):
    """Prints every hook call. It changes nothing."""

    def __init__(self, label: str, indent: str) -> None:
        super().__init__()
        self.label = label
        self.indent = indent  # only the wrap_* hooks nest, so only they get indented

    @property
    def name(self) -> str:
        return self.label  # two instances of one class need two different names

    def before_agent(self, state: AgentState, runtime: Runtime):
        print(f"{self.label}.before_agent")

    def before_model(self, state: AgentState, runtime: Runtime):
        print(f"{self.label}.before_model    (messages in state: {len(state['messages'])})")

    def wrap_model_call(self, request: ModelRequest, handler):
        # request.runtime is a Runtime - the same one before_model gets
        print(f"{self.indent}{self.label}.wrap_model_call -> in")
        response = handler(request)  # the next middleware - or the model itself
        print(f"{self.indent}{self.label}.wrap_model_call <- out   (model {said(response)})")
        return response

    def after_model(self, state: AgentState, runtime: Runtime):
        print(f"{self.label}.after_model")

    def wrap_tool_call(self, request: ToolCallRequest, handler):
        # request.runtime is a ToolRuntime - the same object the tool gets (lesson 14)
        print(f"{self.indent}{self.label}.wrap_tool_call  -> in    ({request.tool_call['name']})")
        result = handler(request)  # the next middleware - or the tool itself
        print(f"{self.indent}{self.label}.wrap_tool_call  <- out")
        return result

    def after_agent(self, state: AgentState, runtime: Runtime):
        print(f"{self.label}.after_agent")


# --- 1. The order ---------------------------------------------------------------
title("1) Two tracers: middleware=[outer, inner]")

agent = create_agent(
    model=llm,
    tools=[get_weather],
    system_prompt=SYSTEM_PROMPT,
    middleware=[Tracer("outer", ""), Tracer("inner", "    ")],
)

result = agent.invoke({"messages": [{"role": "user", "content": "What is the weather in Prague?"}]})
print(f"\nAGENT: {result['messages'][-1].text}")

print(
    "\nRead it like this:\n"
    "  before_*  run in list order:     outer, then inner\n"
    "  after_*   run in reverse order:  inner, then outer\n"
    "  wrap_*    nest like an onion:    outer -> inner -> model/tool -> inner -> outer"
)


# --- 2. Decorators: a hook is just a function ------------------------------------
title("2) @wrap_model_call times the model, @before_model can stop the agent")


@wrap_model_call
def timer(request: ModelRequest, handler):
    start = time.perf_counter()
    response = handler(request)
    print(f"   [timer] model call: {time.perf_counter() - start:.1f} s, model {said(response)}")
    return response


@before_model(can_jump_to=["end"])
def no_passwords(state: AgentState, runtime: Runtime):
    last = state["messages"][-1]
    if last.type == "human" and "password" in last.text.lower():
        print("   [no_passwords] blocked - the model is never called")
        # our own answer, then jump to the end. No handler, no model call, no tokens.
        return {"messages": [AIMessage("I cannot help with passwords. Please ask IT.")], "jump_to": "end"}
    return None


agent = create_agent(
    model=llm,
    tools=[get_weather],
    system_prompt=SYSTEM_PROMPT,
    middleware=[no_passwords, timer],
)

for question in ["What is the weather in Brno?", "What is the admin password of the weather server?"]:
    print(f"\nYOU:   {question}")
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    print(f"AGENT: {result['messages'][-1].text}")

print(
    "\nTakeaway: a middleware sees every step of the agent loop. It can watch it "
    "(tracer, timer), change it, or stop it (no_passwords). Every built-in "
    "middleware in scripts 2-7 is made of these same 6 hooks."
)
