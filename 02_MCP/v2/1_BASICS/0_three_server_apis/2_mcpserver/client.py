"""Hello-world MCP client — official SDK, high-level API.

    import : from mcp.client import Client

`Client` is new in mcp 2.0.0. It accepts:
  - a Server / MCPServer instance  -> in-process, no JSON-RPC framing
  - a URL string                   -> Streamable HTTP
  - a Transport                    -> e.g. stdio_client(...)

    uv run python client.py
"""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(stdio_client(params)) as client:
        # mode="auto" (default) probes server/discover, falling back to the
        # legacy initialize handshake only for pre-2026 servers.
        print("protocol:", client.protocol_version)

        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])

        result = await client.call_tool("add", {"a": 2, "b": 3})
        # The official client gives you both representations.
        print("add(2, 3) =", result.content[0].text)
        print("structured:", result.structured_content)


if __name__ == "__main__":
    asyncio.run(main())
