"""Ask for a specific version, and see what a VersionFilter does."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        tools = await client.list_tools()
        print("tools exposed:", [t.name for t in tools])

        # Default: the HIGHEST version wins.
        default = await client.call_tool("shipping_quote", {"weight_kg": 4})
        print("default        ->", default.content[0].text)

        # Explicitly pin a version.
        v1 = await client.call_tool("shipping_quote", {"weight_kg": 4}, version="1.0")
        print("version='1.0'  ->", v1.content[0].text)

        v2 = await client.call_tool(
            "shipping_quote", {"weight_kg": 4, "express": True}, version="2.0"
        )
        print("version='2.0'  ->", v2.content[0].text)

    print("\n--- behind VersionFilter(version_lt='2.0') ---")
    async with Client("server_v1_only.py") as frozen:
        default = await frozen.call_tool("shipping_quote", {"weight_kg": 4})
        print("default        ->", default.content[0].text)
        try:
            await frozen.call_tool("shipping_quote", {"weight_kg": 4}, version="2.0")
            print("version='2.0'  -> unexpectedly succeeded")
        except Exception as e:
            print("version='2.0'  -> refused:", type(e).__name__)


if __name__ == "__main__":
    asyncio.run(main())
