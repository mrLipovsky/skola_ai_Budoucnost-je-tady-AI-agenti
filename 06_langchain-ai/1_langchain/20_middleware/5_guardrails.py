"""Guardrails - keep personal data (PII) away from the model.

PII = personally identifiable information: emails, card numbers, IP
addresses. Once it is in a prompt, it is in the provider's logs, in your
traces, and in the saved thread. PIIMiddleware finds it in before_model and
handles it with one of 4 strategies:

    redact   jana@example.com     -> [REDACTED_EMAIL]
    mask     4111 1111 1111 1111  -> **** **** **** 1111
    hash     jana@example.com     -> <email_hash:1a2b3c4d>  (same input, same hash)
    block    raise PIIDetectionError - the model is never called

One middleware handles one PII type. Built in: email, credit_card, ip,
mac_address, url. Any other type: give it a regex or a function.

The other big guardrail is a person: HumanInTheLoopMiddleware pauses the agent
before a tool runs. It has its own lesson: 30_human_in_loop.

    uv run 5_guardrails.py
"""

from langchain.agents import create_agent
from langchain.agents.middleware import PIIDetectionError, PIIMiddleware, wrap_model_call
from langchain.tools import tool

from model import llm, title

SYSTEM_PROMPT = "You are a support assistant. Answer in one or two short sentences."
# only for an agent WITH tools - without tools, E4B writes fake tool calls as text
TOOLS_PROMPT = " Use the tools. Do not ask, just call them."


@tool
def get_customer(customer_id: int) -> str:
    """Look up a customer by id."""
    return (
        f"Customer {customer_id}: Jana Novak, email jana.novak@example.com, "
        "backup email jana@novak.cz, last login from 192.168.10.24"
    )


@wrap_model_call
def what_the_model_sees(request, handler):
    # the inner layer - it prints the newest user message or tool result as the model gets it
    print(f"   model sees: {request.messages[-1].text}")
    return handler(request)


def ask(middleware: list, question: str, tools: list | None = None) -> None:
    agent = create_agent(
        model=llm,
        tools=tools or [],
        system_prompt=SYSTEM_PROMPT + (TOOLS_PROMPT if tools else ""),
        middleware=[*middleware, what_the_model_sees],
    )
    print(f"YOU:   {question}")
    try:
        result = agent.invoke({"messages": [{"role": "user", "content": question}]})
        print(f"AGENT: {result['messages'][-1].text}")
        # the checkpointer would save these same messages: the tool result if any, else the question
        saved = next((m for m in result["messages"] if m.type == "tool"), result["messages"][0])
        print(f"   in state, {saved.type}: {saved.text}")
    except PIIDetectionError as exc:
        print(f"BLOCKED: {exc}")


# --- 1. redact ------------------------------------------------------------------
title("1) redact - the email never reaches the model")
ask(
    [PIIMiddleware("email", strategy="redact")],
    "I am Jana, my email is jana.novak@example.com. Write a one-line email signature with my name and my email.",
)

# --- 2. mask --------------------------------------------------------------------
title("2) mask - keep the last 4 digits, so a person can still tell cards apart")
ask(
    [PIIMiddleware("credit_card", strategy="mask")],
    "My card 4111 1111 1111 1111 was charged twice. Write one sentence for my bank.",
)

# --- 3. block, with your own detector ---------------------------------------------
title("3) block - a custom regex for API keys, and no model call at all")
ask(
    [PIIMiddleware("api_key", detector=r"sk-[A-Za-z0-9]{20,}", strategy="block")],
    "Why does this key not work? sk-live7Hq2Xc9Lm4Pz8Rt1Vb6N",
)

# --- 4. tool results ------------------------------------------------------------
title("4) apply_to_tool_results - clean what the TOOLS return, too")
ask(
    [
        PIIMiddleware("email", strategy="hash", apply_to_tool_results=True),
        PIIMiddleware("ip", strategy="redact", apply_to_tool_results=True),
    ],
    "How many email addresses does customer 7 have?",
    tools=[get_customer],
)

print(
    "\nTakeaway: the data is cleaned BEFORE the model call, and the cleaned "
    "version is what the checkpointer saves. 'hash' still lets the model count "
    "and compare values it cannot read."
)
