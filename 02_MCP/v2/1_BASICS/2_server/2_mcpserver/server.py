"""1.2 The server object — official MCPServer.

Same idea as FastMCP, different constructor. Note the v2-specific parameters
that FastMCP does not expose directly: `extensions`, `cache_hints`,
`subscriptions`, `request_state_security`.

    uv run python server.py
"""

from mcp.server import MCPServer

server = MCPServer(
    name="library-mcpserver",
    version="1.0.0",
    instructions="A tiny library catalogue. Use search_books to find books.",
    website_url="https://example.com/library",
    # v2 additions live here:
    #   extensions=[...]              -> io.modelcontextprotocol/tasks etc.
    #   cache_hints={...}             -> ttlMs / cacheScope (chapter 6.5)
    #   subscriptions=SubscriptionBus -> subscriptions/listen (chapter 6.4)
)


@server.tool()
def ping() -> str:
    """Return a liveness string."""
    return "pong"


if __name__ == "__main__":
    server.run(transport="stdio")
