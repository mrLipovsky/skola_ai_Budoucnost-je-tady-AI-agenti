"""Tool selection and tool emulation - two middlewares that call a second LLM.

LLMToolSelectorMiddleware
    Every tool schema goes into every model call. 12 tools = 12 schemas =
    many tokens, and a small model picks the wrong tool more often. This
    middleware first asks an LLM "which tools does this question need?", then
    sends the main model only those (wrap_model_call changes request.tools).

LLMToolEmulator
    For tests. An LLM invents the result of a tool, and the real tool never
    runs (wrap_tool_call does not call handler). Use it for tools you must not
    run in a test: charge a card, send an email, call a paid API.

Here both use the same local model as the agent, because Unsloth holds one
model at a time. In production, the selector is often a small, cheap model.

    uv run 6_tool_selection.py
"""

import json

from langchain.agents import create_agent
from langchain.agents.middleware import LLMToolEmulator, LLMToolSelectorMiddleware, wrap_model_call
from langchain.tools import tool
from langchain_core.utils.function_calling import convert_to_openai_tool

from model import llm, title

SYSTEM_PROMPT = (
    "You are a travel and office assistant. Use the tools. Do not ask, just call them. "
    "Answer in one or two short sentences."
)


@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city."""
    return f"{city}: 22 °C, sunny"


@tool
def get_time_zone(city: str) -> str:
    """Get the time zone of a city."""
    return f"{city}: UTC+0 (WET)" if city.lower() == "lisbon" else f"{city}: UTC+1 (CET)"


@tool
def get_exchange_rate(currency: str) -> str:
    """Get today's exchange rate from EUR to a currency, as a 3-letter ISO code."""
    return f"1 EUR = 1.08 {currency}"


@tool
def get_stock_price(ticker: str) -> str:
    """Get the latest stock price for a ticker symbol."""
    return f"{ticker}: 187.20 USD"


@tool
def search_flights(origin: str, destination: str, date: str) -> str:
    """Search flights between two cities on a date (YYYY-MM-DD)."""
    return f"3 flights {origin} -> {destination} on {date}, from 89 EUR"


@tool
def book_hotel(city: str, nights: int) -> str:
    """Book a hotel room in a city for some nights."""
    return f"Booked: Hotel Central, {city}, {nights} nights"


@tool
def send_email(to: str, subject: str) -> str:
    """Send an email."""
    return f"Email to {to} sent"


@tool
def create_calendar_event(title: str, date: str) -> str:
    """Create an event in the calendar on a date (YYYY-MM-DD)."""
    return f"Event '{title}' on {date} created"


@tool
def translate_text(text: str, language: str) -> str:
    """Translate a text into a language."""
    return f"[{language}] {text}"


@tool
def get_news(topic: str) -> str:
    """Get the top 3 news headlines about a topic."""
    return f"3 headlines about {topic}"


@tool
def calculate_tip(bill: float, percent: float) -> str:
    """Calculate the tip for a restaurant bill."""
    return f"Tip: {bill * percent / 100:.2f}"


@tool
def track_package(tracking_number: str) -> str:
    """Track a parcel by its tracking number."""
    return f"{tracking_number}: in transit, arrives tomorrow"


TOOLS = [
    get_weather, get_time_zone, get_exchange_rate, get_stock_price, search_flights, book_hotel,
    send_email, create_calendar_event, translate_text, get_news, calculate_tip, track_package,
]


def schema_chars(tools) -> int:
    # about what the tool schemas add to EVERY model call
    return sum(len(json.dumps(convert_to_openai_tool(t))) for t in tools)


@wrap_model_call
def what_the_model_sees(request, handler):
    names = [t.name for t in request.tools]
    print(f"   main model sees {len(names)} tools ({schema_chars(request.tools)} chars of schema): {names}")
    return handler(request)


def ask(agent, question: str) -> None:
    print(f"\nYOU:   {question}")
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    print(f"AGENT: {result['messages'][-1].text}")


QUESTION = "What is the weather in Lisbon, and which time zone is it in?"

# --- 1. All 12 tools, every call -------------------------------------------------
title("1) No selector - every model call carries all 12 tool schemas")

agent = create_agent(model=llm, tools=TOOLS, system_prompt=SYSTEM_PROMPT, middleware=[what_the_model_sees])
ask(agent, QUESTION)

# --- 2. LLMToolSelectorMiddleware -----------------------------------------------
title("2) LLMToolSelectorMiddleware(max_tools=3) - an LLM picks the tools first")

agent = create_agent(
    model=llm,
    tools=TOOLS,
    system_prompt=SYSTEM_PROMPT,
    middleware=[
        LLMToolSelectorMiddleware(model=llm, max_tools=3),  # outer: picks the tools ...
        what_the_model_sees,  # ... inner: sees only the picked ones
    ],
)
ask(agent, QUESTION)
ask(agent, "Where is my parcel ZX-1234?")

# --- 3. LLMToolEmulator ---------------------------------------------------------
title("3) LLMToolEmulator(tools=['charge_card']) - test without charging a real card")


@tool
def get_order_total(order_id: int) -> str:
    """Get the total price of an order."""
    print(f"   REAL tool: get_order_total({order_id})")
    return f"Order {order_id}: 129.90 EUR"


@tool
def charge_card(order_id: int, amount_eur: float) -> str:
    """Charge the customer's saved card for an order."""
    raise RuntimeError("this would charge a REAL card")  # must never run in a test


agent = create_agent(
    model=llm,
    tools=[get_order_total, charge_card],
    system_prompt=SYSTEM_PROMPT,
    middleware=[LLMToolEmulator(tools=["charge_card"], model=llm)],  # pass model= - the default is deprecated
)
result = agent.invoke({"messages": [{"role": "user", "content": "Charge the total of order 1234 to the customer's card."}]})
for message in result["messages"]:
    if message.type == "tool":
        print(f"   tool result {message.name}: {message.text.strip()[:120]}")
print(f"AGENT: {result['messages'][-1].text}")

print(
    "\nTakeaway: both middlewares put an LLM call where your code would be. The "
    "selector cuts the schemas the main model reads, but it can pick wrong - "
    "use always_include=[...] for tools that must stay. The emulator lets you "
    "test the agent's flow without side effects - it only fakes the tools you name."
)
