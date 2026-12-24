"""1.5 client — ClientSession."""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())

            listed = await session.list_prompts()
            for p in listed.prompts:
                args = ", ".join(a.name for a in (p.arguments or []))
                print(f"- {p.name}({args}): {p.description}")

            rendered = await session.get_prompt(
                "review_book", {"title": "Dune", "tone": "enthusiastic"}
            )
            print("\nrendered:")
            for m in rendered.messages:
                print(f"  [{m.role}] {m.content.text}")


if __name__ == "__main__":
    asyncio.run(main())
