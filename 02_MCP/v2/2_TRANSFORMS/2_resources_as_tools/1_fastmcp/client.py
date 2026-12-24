"""A deliberately tool-only client: it never calls resources/* directly."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        tools = await client.list_tools()
        print("tools:", [(t.name, t.annotations.read_only_hint if t.annotations else None) for t in tools])

        listed = await client.call_tool("list_resources", {})
        print("\nlist_resources ->")
        print(" ", listed.content[0].text[:400])

        one = await client.call_tool("read_resource", {"uri": "library://books/b2"})
        print("\nread_resource(library://books/b2) ->")
        print(" ", one.content[0].text[:300])


if __name__ == "__main__":
    asyncio.run(main())
