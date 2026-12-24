"""6.3 client — the official Client automates the MRTR retry.

Supply an elicitation_callback and mcp/client/_input_required.py will:
  1. see resultType == "input_required"
  2. satisfy each entry in inputRequests via your callback
  3. re-issue the ORIGINAL call with input_responses + request_state

`input_required_max_rounds` guards against a server that loops forever
(InputRequiredRoundsExceededError).
"""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp_types import ElicitResult


async def elicitation_callback(context, params):
    message = params["message"] if isinstance(params, dict) else params.message
    print("  [round 1] server asks:", message)
    # A real client would prompt the user here.
    return ElicitResult(action="accept", content={"days": 14})


async def main() -> None:
    p = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(stdio_client(p), elicitation_callback=elicitation_callback) as c:
        result = await c.call_tool("borrow_book", {"title": "Dune"})
        print("  [round 2]", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
