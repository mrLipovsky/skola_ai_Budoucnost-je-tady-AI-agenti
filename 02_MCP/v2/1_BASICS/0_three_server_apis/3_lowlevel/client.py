"""Hello-world MCP client — official SDK, LOW-LEVEL API.

    import : from mcp.client.session import ClientSession

ClientSession is the raw session object. You manage the transport streams and
the version negotiation yourself.

Version negotiation, 2026-07-28 style:

    discovered = await session.discover()   # server/discover RPC
    session.adopt(discovered)               # adopt version + capabilities

`session.initialize()` also still exists, but that is the DEPRECATED
handshake path, kept only for talking to pre-2026 servers.

    uv run python client.py
"""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            discovered = await session.discover()
            session.adopt(discovered)

            print("protocol:", session.protocol_version)
            print("server:", session.server_info.name if session.server_info else None)

            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])

            result = await session.call_tool("add", {"a": 2, "b": 3})
            print("add(2, 3) =", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
