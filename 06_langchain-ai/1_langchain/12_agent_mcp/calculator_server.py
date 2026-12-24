"""A tiny MCP server of our own. It is stateless: every call stands alone.

1_stateless.py and 2_stateful.py start it over stdio, so there is nothing
to run by hand.
Run it alone with:
    uv run calculator_server.py
"""

from fastmcp import FastMCP

mcp = FastMCP("calculator")


@mcp.tool
def multiply(a: float, b: float) -> float:
    """Multiply two numbers, for example a share price by a number of shares."""
    return a * b


@mcp.tool
def add(a: float, b: float) -> float:
    """Add two numbers."""
    return a + b


if __name__ == "__main__":
    mcp.run(show_banner=False)
