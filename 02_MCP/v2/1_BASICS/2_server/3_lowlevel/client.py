"""1.2 client — call server/discover explicitly and inspect the result."""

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
            print("instructions:", session.instructions)
            print("capabilities:", session.server_capabilities)

            result = await session.call_tool("ping", {})
            print("ping ->", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
