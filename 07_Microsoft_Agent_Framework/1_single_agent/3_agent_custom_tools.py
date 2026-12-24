import asyncio
import os
from agent_framework import Agent, tool
from agent_framework.openai import OpenAIChatCompletionClient
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()


# Tools
@tool(
    name="get_stock_price",
    description="Get the current stock price for a given ticker symbol.",
)
def get_stock_price(ticker: str) -> dict:
    """Retrieve the current stock price for a given ticker symbol.

    Args:
        ticker: The stock ticker symbol (e.g., 'AAPL', 'GOOGL').

    Returns:
        A dictionary containing:
            - 'ticker': The provided ticker symbol.
            - 'current_price': The current stock price, or None if unavailable.
    """
    ticker_info = yf.Ticker(ticker).info
    current_price = ticker_info.get("currentPrice")
    return {"ticker": ticker, "current_price": current_price}


@tool(
    name="get_dividend_date",
    description="Get the next dividend date for a given ticker symbol.",
)
def get_dividend_date(ticker: str) -> dict:
    """Retrieve the next dividend date for a given ticker symbol.

    Args:
        ticker: The stock ticker symbol (e.g., 'AAPL', 'GOOGL').

    Returns:
        A dictionary containing:
            - 'ticker': The provided ticker symbol.
            - 'dividend_date': The date of the next dividend payment (as a UNIX timestamp), or None if unavailable.
    """
    ticker_info = yf.Ticker(ticker).info
    dividend_date = ticker_info.get("dividendDate")
    return {"ticker": ticker, "dividend_date": dividend_date}


async def main():

    # model - Gemma 4 26B, running locally in Unsloth Studio (see 0_model/unsloth)
    model = OpenAIChatCompletionClient(
        model="unsloth/gemma-4-26B-A4B-it-qat-GGUF",
        base_url="http://localhost:8888/v1",
        api_key=os.getenv("UNSLOTH_API_KEY"),  # Unsloth needs a real API key
    )

    # agent
    agent = Agent(
        client=model,
        instructions="You are an AI agent.",
        tools=[get_stock_price, get_dividend_date],
    )

    query = "What is a price of MSFT?"
    print(f"User: {query}")

    # Sync
    result = await agent.run(query)
    print(f"Result: {result}\n")

    # Async with streaming
    async for chunk in agent.run(
        query,
        stream=True,
    ):
        if hasattr(chunk, 'text') and chunk.text:
            print(chunk.text, end="")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
