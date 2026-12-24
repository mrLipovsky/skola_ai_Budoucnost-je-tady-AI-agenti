"""1.5 Prompts — FastMCP.

A prompt is a reusable, parameterised message template the USER picks
(a slash-command, a menu item) — unlike a tool, which the MODEL picks.
"""

from fastmcp import FastMCP

mcp = FastMCP("prompts-fastmcp")


@mcp.prompt
def review_book(title: str, tone: str = "neutral") -> str:
    """Draft a book review."""
    return f"Write a {tone} review of the book '{title}'. Three paragraphs."


@mcp.prompt
def compare_books(first: str, second: str) -> str:
    """Compare two books."""
    return f"Compare '{first}' and '{second}'. Cover themes, style and impact."


if __name__ == "__main__":
    mcp.run(show_banner=False)
