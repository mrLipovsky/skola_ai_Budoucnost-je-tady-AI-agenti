"""1.5 Prompts — official MCPServer."""

from mcp.server import MCPServer

server = MCPServer("prompts-mcpserver")


@server.prompt()
def review_book(title: str, tone: str = "neutral") -> str:
    """Draft a book review."""
    return f"Write a {tone} review of the book '{title}'. Three paragraphs."


@server.prompt()
def compare_books(first: str, second: str) -> str:
    """Compare two books."""
    return f"Compare '{first}' and '{second}'. Cover themes, style and impact."


if __name__ == "__main__":
    server.run(transport="stdio")
