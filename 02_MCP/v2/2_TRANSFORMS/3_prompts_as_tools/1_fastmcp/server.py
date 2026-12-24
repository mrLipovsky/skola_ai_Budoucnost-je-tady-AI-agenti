"""Prompts as tools  (FastMCP 3.0.0+).

Same idea as 2.2, for prompts:

    list_prompts()             -> JSON describing prompts + arguments
    get_prompt(name, args)     -> the rendered messages

Also takes a *server*, not a provider. If you want to expose only SOME
prompts, build a dedicated sub-server containing just those and transform it.
"""

from fastmcp import FastMCP
from fastmcp.server.transforms import PromptsAsTools

mcp = FastMCP("prompts-as-tools")


@mcp.prompt
def review_book(title: str, tone: str = "neutral") -> str:
    """Draft a book review."""
    return f"Write a {tone} review of the book '{title}'. Three paragraphs."


@mcp.prompt
def compare_books(first: str, second: str) -> str:
    """Compare two books."""
    return f"Compare '{first}' and '{second}'."


mcp.add_transform(PromptsAsTools(mcp))

if __name__ == "__main__":
    mcp.run(show_banner=False)
