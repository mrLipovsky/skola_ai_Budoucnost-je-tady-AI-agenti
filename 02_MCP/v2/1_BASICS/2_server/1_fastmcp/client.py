"""1.2 client — read the server's identity."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        # Same accessors as the official client — handy when comparing.
        info = client.server_info
        print("name:", info.name if info else None)
        print("version:", info.version if info else None)
        print("protocol:", client.protocol_version)
        print("instructions:", client.instructions)

        result = await client.call_tool("ping", {})
        print("ping ->", result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
