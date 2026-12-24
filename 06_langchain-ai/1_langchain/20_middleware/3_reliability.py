"""Reliability - try again, fall back, and survive errors.

Models and tools fail: a server is down, a network call times out, an API gets
bad input. Without middleware, one exception ends the whole run.

    ModelRetryMiddleware     calls the same model again, after a pause (backoff)
    ModelFallbackMiddleware  calls the next model in a list
    ToolRetryMiddleware      calls the same tool again, after a pause
    ToolErrorMiddleware      turns a tool exception into an error message for
                             the model, so the model can react to it

The model that fails here is real: a ChatOpenAI that points at a port where
nothing listens. The tool failures are simulated in the tool code.

    uv run 3_reliability.py
"""

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelFallbackMiddleware,
    ModelRetryMiddleware,
    ToolErrorMiddleware,
    ToolRetryMiddleware,
    wrap_model_call,
)
from langchain.tools import tool
from langchain_openai import ChatOpenAI

from model import llm, title

# a "cloud model" that is down - nothing listens on port 1
broken = ChatOpenAI(
    model="gpt-down",
    base_url="http://localhost:1/v1",
    api_key="none",
    max_retries=0,  # the OpenAI client retries by itself - turn it off, the middleware does it here
)

SYSTEM_PROMPT = (
    "You are a currency assistant. Use the tools. Do not ask, just call them. "
    "Answer in one short sentence."
)

RATES = {"USD": 1.08, "CZK": 25.2, "GBP": 0.85}  # demo values, not real rates
timeouts_left = 0


@tool
def get_exchange_rate(currency: str) -> str:
    """Get today's exchange rate from EUR to a currency. Use a 3-letter ISO code, for example USD."""
    global timeouts_left
    currency = currency.upper()
    if timeouts_left > 0:
        timeouts_left -= 1
        print(f"   tool: get_exchange_rate({currency!r}) -> TimeoutError")
        raise TimeoutError("the rate API did not answer in 5 s")
    if currency not in RATES:
        print(f"   tool: get_exchange_rate({currency!r}) -> ValueError")
        raise ValueError(f"unknown currency {currency!r}")
    print(f"   tool: get_exchange_rate({currency!r}) -> {RATES[currency]}")
    return f"1 EUR = {RATES[currency]} {currency}"


@wrap_model_call
def show_attempts(request, handler):
    # the INNERMOST middleware: it sees every single call to a model
    print(f"   model call -> {request.model.model_name}")
    return handler(request)


def ask(agent, question: str) -> None:
    print(f"YOU:   {question}")
    try:
        result = agent.invoke({"messages": [{"role": "user", "content": question}]})
        print(f"AGENT: {result['messages'][-1].text}")
    except Exception as exc:
        print(f"CRASH: {type(exc).__name__}: {exc} - the run is lost")


# fast pauses for the demo: 0.5 s, then 1 s (initial_delay * backoff_factor ** n)
RETRY = {"initial_delay": 0.5, "backoff_factor": 2.0, "jitter": False}

# --- 1. ModelRetryMiddleware ----------------------------------------------------
title("1) ModelRetryMiddleware - the model is down, 1 call + 2 retries")

agent = create_agent(
    model=broken,
    middleware=[ModelRetryMiddleware(max_retries=2, **RETRY), show_attempts],
)
ask(agent, "What is 1 EUR in USD?")
print("   -> no crash: on_failure='continue' (the default) turns the error into an answer")

# --- 2. ModelFallbackMiddleware -------------------------------------------------
title("2) ModelFallbackMiddleware - the model is down, the next one answers")

agent = create_agent(
    model=broken,
    tools=[get_exchange_rate],
    system_prompt=SYSTEM_PROMPT,
    middleware=[ModelFallbackMiddleware(llm), show_attempts],
)
ask(agent, "What is 1 EUR in USD?")
print("   -> EVERY model call starts with the broken model again. The fallback does not remember.")

# --- 3. Both together - the order matters ----------------------------------------
title("3) [fallback, retry] - retry the broken model, THEN fall back")

print("a) retry with on_failure='continue' (the default):")
agent = create_agent(
    model=broken,
    tools=[get_exchange_rate],
    system_prompt=SYSTEM_PROMPT,
    middleware=[
        ModelFallbackMiddleware(llm),  # outer
        ModelRetryMiddleware(max_retries=2, **RETRY),  # inner
        show_attempts,
    ],
)
ask(agent, "What is 1 EUR in USD?")
print("   -> the retry returned an error ANSWER, not an exception. The fallback never ran.\n")

print("b) retry with on_failure='error':")
agent = create_agent(
    model=broken,
    tools=[get_exchange_rate],
    system_prompt=SYSTEM_PROMPT,
    middleware=[
        ModelFallbackMiddleware(llm),
        ModelRetryMiddleware(max_retries=2, on_failure="error", **RETRY),  # re-raise
        show_attempts,
    ],
)
ask(agent, "What is 1 EUR in USD?")
print("   -> 3 calls to the broken model, then the fallback. The fallback goes through retry too.")

# --- 4. A tool exception without middleware -------------------------------------
title("4) No middleware - one tool exception ends the run")

agent = create_agent(model=llm, tools=[get_exchange_rate], system_prompt=SYSTEM_PROMPT)
timeouts_left = 1
ask(agent, "What is 1 EUR in GBP?")

# --- 5. ToolRetryMiddleware -----------------------------------------------------
title("5) ToolRetryMiddleware - the API times out twice, the 3rd call works")

agent = create_agent(
    model=llm,
    tools=[get_exchange_rate],
    system_prompt=SYSTEM_PROMPT,
    middleware=[
        ToolRetryMiddleware(
            tools=["get_exchange_rate"],
            retry_on=(TimeoutError,),  # retry only what can heal by itself
            max_retries=3,
            **RETRY,
        )
    ],
)
timeouts_left = 2
ask(agent, "What is 1 EUR in GBP?")
print("   -> the model never saw the 2 timeouts")

# --- 6. ToolErrorMiddleware -----------------------------------------------------
title("6) ToolErrorMiddleware - a bad input becomes a message the model can read")


def on_error(exc, request):
    if isinstance(exc, ValueError):
        message = f"Error: {exc}. Known currencies: {', '.join(RATES)}."
        print(f"   on_error: the model gets {message!r}")
        return message
    return None  # anything else: raise as usual - do not show internal errors to the model


agent = create_agent(
    model=llm,
    tools=[get_exchange_rate],
    system_prompt=SYSTEM_PROMPT,
    middleware=[ToolErrorMiddleware(on_error)],
)
ask(agent, "What is 1 EUR in XYZ?")

print(
    "\nTakeaway: retry what can heal by itself (timeouts, 503), fall back when a "
    "provider is down, and turn bad input into a message the model can read. "
    "In a stack, the first middleware is the outer layer - and the inner one "
    "must raise, or the outer one never sees the failure."
)
