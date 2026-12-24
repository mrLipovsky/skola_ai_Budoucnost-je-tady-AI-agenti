"""Hello-world MCP server — official SDK, high-level API.

    pip/uv package : mcp==2.0.0
    import         : from mcp.server import MCPServer

NOTE: this class used to live at `mcp.server.fastmcp.FastMCP` (mcp 1.x).
That module was REMOVED in mcp 2.0.0 and renamed to `mcp.server.mcpserver`.
It is unrelated to the standalone `fastmcp` package, despite the shared history.

Run directly (stdio):   uv run python server.py
Driven by the client:   uv run python client.py
"""

from mcp.server import MCPServer

server = MCPServer("hello-mcpserver")


@server.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


if __name__ == "__main__":
    server.run(transport="stdio")
