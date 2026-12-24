"""Web search, and a note about why it is wrapped rather than used raw.

The researcher sub-agent gets exactly one tool. Everything about how the result
is SHAPED happens here, not in the prompt, because the shape is what decides
how much of the sub-agent's context window a single search consumes.
"""

from ddgs import DDGS
from langchain_core.tools import tool

# Per-snippet character budget. Raw search results are mostly boilerplate, and
# a sub-agent that runs 3 searches at 5 results each is holding 15 snippets -
# at 1000 characters that is most of a small context window spent on navigation
# chrome and cookie banners.
SNIPPET_CHARS = 280
MAX_RESULTS = 5


@tool
def web_search(query: str) -> str:
    """Search the web and return the top results as title, URL and snippet.

    Use specific, targeted queries. Prefer several narrow searches over one
    broad one.

    Args:
        query: A search query, phrased as you would type it into a search box.
    """
    try:
        results = DDGS().text(query, max_results=MAX_RESULTS)
    except Exception as exc:
        # >> RETURNED AS TEXT, NOT RAISED. A tool that raises kills the agent
        # >> run; a tool that reports its failure lets the agent try a
        # >> different query or carry on with what it already has. DuckDuckGo
        # >> rate-limits, and one throttled search in a 6-search research run
        # >> should cost one search, not the whole brief.
        return f"Search failed: {type(exc).__name__}: {exc}. Try a different query."

    if not results:
        return "No results for that query. Try different wording."

    return "\n\n".join(
        f"{r['title']}\n{r['href']}\n{r['body'][:SNIPPET_CHARS]}" for r in results
    )
