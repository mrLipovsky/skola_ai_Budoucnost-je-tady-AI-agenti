import logging
import os
from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field
from tavily import AsyncTavilyClient

logger = logging.getLogger(__name__)


async def web_search(
    query: Annotated[str, Field(description="Search query")],
    max_results: Annotated[int, Field(description="Maximum number of results to return")] = 5,
    include_raw_content: Annotated[
        bool, Field(description="Include the raw page content in the results")
    ] = False,
) -> str:
    """Search the web using Tavily API for current information."""
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ToolError("TAVILY_API_KEY is not set on the MCP server")

    client = AsyncTavilyClient(api_key=api_key)
    response = await client.search(
        query=query,
        max_results=max_results,
        include_raw_content=include_raw_content,
    )

    results = []
    for idx, result in enumerate(response.get("results", []), 1):
        formatted = f"\n{idx}. **{result.get('title', 'No title')}**"
        formatted += f"\n   URL: {result.get('url', 'No URL')}"
        formatted += f"\n   {result.get('content', 'No content')}"
        if include_raw_content and result.get("raw_content"):
            formatted += f"\n   Raw content: {result['raw_content'][:2000]}"
        if result.get("score"):
            formatted += f"\n   Relevance: {result['score']:.2f}"
        results.append(formatted)

    logger.info("web search %r -> %d results", query, len(results))
    if not results:
        return f"No results found for query: {query}"
    return f"Search Results for '{query}':\n" + "\n".join(results)
