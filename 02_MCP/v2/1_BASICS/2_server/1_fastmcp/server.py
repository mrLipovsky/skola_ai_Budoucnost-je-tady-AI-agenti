"""1.2 The server object — FastMCP.

Constructor options that shape how clients see your server. Transports are
lesson 1.1.

    uv run python server.py
"""

from fastmcp import FastMCP

mcp = FastMCP(
    name="library-fastmcp",
    version="1.0.0",
    # `instructions` is sent to the client and shown to the LLM: say what this
    # server is FOR, not what it contains.
    instructions="A tiny library catalogue. Use search_books to find books.",
    website_url="https://example.com/library",
    # Hide internal exception text from clients (leaks stack traces otherwise).
    mask_error_details=True,
)


@mcp.tool
def ping() -> str:
    """Return a liveness string."""
    return "pong"


if __name__ == "__main__":
    mcp.run(show_banner=False)
