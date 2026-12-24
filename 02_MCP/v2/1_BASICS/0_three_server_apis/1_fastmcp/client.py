"""Hello-world MCP client — FastMCP flavour.

Spawns server.py as a stdio subprocess and drives it.

    uv run python client.py
"""

import asyncio

from fastmcp import Client


async def main() -> None:
    # Passing a .py path makes FastMCP spawn it over stdio for you.
    async with Client("server.py") as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools])

        result = await client.call_tool("add", {"a": 2, "b": 3})
        # FastMCP unwraps structured output for you -> .data
        print("add(2, 3) =", result.data)


if __name__ == "__main__":
    asyncio.run(main())
