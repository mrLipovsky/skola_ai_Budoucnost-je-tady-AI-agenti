import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from tools import get_dividend_date, get_stock_price  # the same two tools as lesson 11

load_dotenv()


# NEW in this lesson: the shape of the final answer (Pydantic, like lesson 04)
class StockReport(BaseModel):
    """A short report about one stock."""

    ticker: str = Field(description="The ticker symbol, for example MSFT")
    current_price: float = Field(description="The price from get_stock_price")
    currency: str = Field(description="The currency from get_stock_price")
    next_dividend_date: str | None = Field(description="The date from get_dividend_date")
    summary: str = Field(description="One sentence for an investor")


# model - gemma 4 (e4b) running locally in Unsloth Studio
llm = ChatOpenAI(
    model="unsloth/gemma-4-E4B-it-qat-GGUF",
    base_url="http://localhost:8888/v1",
    api_key=os.environ.get("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    max_tokens=8192,  # thinking spends the same budget as the answer
)

# agent - the same as lesson 11, plus response_format
agent = create_agent(
    llm,
    tools=[get_stock_price, get_dividend_date],
    system_prompt=(
        "You are a helpful assistant. Be concise and accurate. "
        # the schema arrives as one more tool - say that it is how to answer
        "When you have the data, give your final answer by calling StockReport."
    ),
    response_format=StockReport,
)

conversation = {
    "messages": [
        {"role": "user", "content": "What is the price of MSFT and when is the next dividend?"}
    ]
}

# call model
res = agent.invoke(conversation)

# the agent loop: the tool calls, then one last "tool call" named StockReport
print("---- Tool calls ----")
for message in res["messages"]:
    for call in getattr(message, "tool_calls", []):
        print(f"{call['name']}({call['args']})")

# the answer as data: a real StockReport object, not a string
report = res["structured_response"]
print("\n---- Structured response ----")
print(type(report))
print(report.model_dump_json(indent=2))
print(f"\n{report.ticker} costs {report.current_price} {report.currency}")
