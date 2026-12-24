"""A tool-only client reaching prompts through generated tools."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        print("tools:", [t.name for t in await client.list_tools()])

        listed = await client.call_tool("list_prompts", {})
        print("\nlist_prompts ->")
        print(" ", listed.content[0].text[:400])

        rendered = await client.call_tool(
            "get_prompt",
            {"name": "review_book", "arguments": {"title": "Dune", "tone": "harsh"}},
        )
        print("\nget_prompt(review_book) ->")
        print(" ", rendered.content[0].text[:300])


if __name__ == "__main__":
    asyncio.run(main())
