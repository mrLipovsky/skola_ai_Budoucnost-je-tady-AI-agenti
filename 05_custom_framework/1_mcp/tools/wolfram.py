import logging
import os
from typing import Annotated

import httpx
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

logger = logging.getLogger(__name__)

# The LLM API returns plain text written for a model to read.
# https://products.wolframalpha.com/llm-api/documentation
URL = "https://www.wolframalpha.com/api/v1/llm-api"


async def wolfram_query(
    query: Annotated[
        str,
        Field(description="Query for Wolfram Alpha, e.g. 'population of France', 'integrate x^2'"),
    ],
) -> str:
    """Query Wolfram Alpha for computational knowledge."""
    app_id = os.getenv("WOLFRAM_APP_ID")
    if not app_id:
        raise ToolError("WOLFRAM_APP_ID is not set on the MCP server")

    params = {"appid": app_id, "input": query, "maxchars": 8000}
    async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
        try:
            response = await client.get(URL, params=params)
        except httpx.TimeoutException as e:
            raise ToolError("Wolfram Alpha query timed out") from e

    if response.status_code == 403:
        raise ToolError("invalid Wolfram Alpha app id, or access denied")
    if response.status_code == 400:
        raise ToolError("invalid query format")
    if response.status_code == 501:
        # 501 = Wolfram Alpha did not understand the input. The body holds
        # suggestions, which help the model rephrase the query.
        raise ToolError(f"Wolfram Alpha did not understand '{query}'. {response.text.strip()}")
    if response.status_code != 200:
        raise ToolError(f"Wolfram Alpha returned status code {response.status_code}")

    result_text = response.text.strip()
    if not result_text:
        return "No results found for your query"

    logger.info("wolfram %r -> %d chars", query, len(result_text))
    return f"Wolfram Alpha result for '{query}':\n\n{result_text}"
