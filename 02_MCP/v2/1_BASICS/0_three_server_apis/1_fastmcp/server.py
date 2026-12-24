"""Hello-world MCP server — FastMCP (Prefect) flavour.

    pip/uv package : fastmcp==4.1.0
    import         : from fastmcp import FastMCP

Run directly (stdio):   uv run python server.py
Driven by the client:   uv run python client.py
"""

from fastmcp import FastMCP

mcp = FastMCP("hello-fastmcp")


@mcp.tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


if __name__ == "__main__":
    # stdio is the default transport.
    # show_banner=False keeps the lesson output readable.
    mcp.run(show_banner=False)
