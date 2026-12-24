"""Two strategies behind response_format - and when each one works.

main.py passes a plain schema: response_format=StockReport. LangChain then
picks a strategy. Here we pick it ourselves:

- ToolStrategy      the schema becomes one more tool. The model "calls" it
                    with the answer. Works with any model that can call tools.
- ProviderStrategy  the server's own JSON mode (OpenAI response_format=json_schema).
                    The server forces every token to fit the schema.

    uv run main-strategies.py           # A and B
    uv run main-strategies.py --fail    # also C: ProviderStrategy WITH tools
"""

import os
import sys

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy, ToolStrategy
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from tools import get_stock_price

load_dotenv()


class Price(BaseModel):
    """The current price of one stock."""

    ticker: str
    price: float = Field(description="The current price")
    currency: str


# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

question = {"messages": [{"role": "user", "content": "What is the price of MSFT?"}]}

# Without the last sentence the model called get_stock_price again and again,
# never the Price tool, until recursion_limit stopped it (seen in 1 of 3 runs).
system_prompt = (
    "You are a helpful assistant. Call each tool only once. "
    "When you have the data, give your final answer by calling the Price tool."
)


def run(title: str, tools: list, response_format) -> None:
    print(f"\n---- {title} ----")
    agent = create_agent(
        llm, tools=tools, system_prompt=system_prompt, response_format=response_format
    )
    try:
        res = agent.invoke(question, config={"recursion_limit": 10})
    except Exception as e:
        print(f"ERROR {type(e).__name__}: {e}")
        return
    calls = [call["name"] for m in res["messages"] for call in getattr(m, "tool_calls", [])]
    print(f"tool calls: {calls}")
    print(f"structured_response: {res['structured_response']!r}")


# A - ToolStrategy: the tool runs, then the model calls the "Price" tool.
#     handle_errors=True (the default) sends a validation error back to the
#     model, so it can try again.
run("A: ToolStrategy + tools", [get_stock_price], ToolStrategy(Price, handle_errors=True))

# B - ProviderStrategy without tools: always valid JSON...
#     but where does the price come from? There is no tool. Look at the number.
run("B: ProviderStrategy, no tools", [], ProviderStrategy(Price))

# C - ProviderStrategy WITH tools. On this server the model answers with a
#     tool call, but the JSON mode expects JSON -> StructuredOutputValidationError.
#     The server then keeps working on the failed request for a while, so the
#     next request is slow. That is why C is opt-in.
if "--fail" in sys.argv:
    run("C: ProviderStrategy + tools", [get_stock_price], ProviderStrategy(Price))
