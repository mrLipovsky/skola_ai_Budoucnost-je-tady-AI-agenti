"""The two tools of lesson 11, used by main.py and main-strategies.py."""

from datetime import datetime, timezone

from langchain.tools import tool
import yfinance as yf


@tool(
    "get_stock_price",
    description="Get the current stock price for a given ticker symbol.",
)
def get_stock_price(ticker: str) -> dict:
    """Retrieve the current stock price for a given ticker symbol."""
    info = yf.Ticker(ticker).info
    return {"ticker": ticker, "current_price": info.get("currentPrice"), "currency": info.get("currency")}


@tool(
    "get_dividend_date",
    description="Get the next dividend date for a given ticker symbol.",
)
def get_dividend_date(ticker: str) -> dict:
    """Retrieve the next dividend date for a given ticker symbol."""
    timestamp = yf.Ticker(ticker).info.get("dividendDate")
    # convert the UNIX timestamp here, in code - the model does not do date maths
    date = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat() if timestamp else None
    return {"ticker": ticker, "dividend_date": date}
