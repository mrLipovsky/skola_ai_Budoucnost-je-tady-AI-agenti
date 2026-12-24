"""A tiny local MCP server (stdio transport) - no API keys needed.

The agent process starts this script itself as a subprocess and talks to it
over stdin/stdout using the Model Context Protocol.
"""

from fastmcp import FastMCP

mcp = FastMCP("currency")

RATES_TO_USD = {
    "USD": 1.0,
    "EUR": 1.09,
    "CZK": 0.043,
    "GBP": 1.27,
    "JPY": 0.0063,
}


@mcp.tool()
def list_supported_currencies() -> str:
    """List the currency codes this server can convert between."""
    return ", ".join(RATES_TO_USD)


@mcp.tool()
def convert_currency(amount: float, from_currency: str, to_currency: str) -> str:
    """Convert an amount between two currencies (e.g. 100 EUR to CZK)."""
    from_currency = from_currency.upper()
    to_currency = to_currency.upper()
    if from_currency not in RATES_TO_USD or to_currency not in RATES_TO_USD:
        return f"Unsupported currency. Supported: {', '.join(RATES_TO_USD)}"
    result = amount * RATES_TO_USD[from_currency] / RATES_TO_USD[to_currency]
    return f"{amount} {from_currency} = {result:.2f} {to_currency}"


if __name__ == "__main__":
    mcp.run(transport="stdio", show_banner=False)
