"""1.2 client — read the server's identity via server/discover."""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(stdio_client(params)) as client:
        info = client.server_info
        print("name:", info.name if info else None)
        print("version:", info.version if info else None)
        print("protocol:", client.protocol_version)
        print("instructions:", client.instructions)

        result = await client.call_tool("ping", {})
        print("ping ->", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
