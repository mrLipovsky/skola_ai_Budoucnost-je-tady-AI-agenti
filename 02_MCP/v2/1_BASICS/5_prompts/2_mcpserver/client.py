"""1.5 client — official Client."""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(stdio_client(params)) as client:
        listed = await client.list_prompts()
        for p in listed.prompts:
            args = ", ".join(a.name for a in (p.arguments or []))
            print(f"- {p.name}({args}): {p.description}")

        rendered = await client.get_prompt(
            "review_book", {"title": "Dune", "tone": "enthusiastic"}
        )
        print("\nrendered:")
        for m in rendered.messages:
            print(f"  [{m.role}] {m.content.text}")


if __name__ == "__main__":
    asyncio.run(main())
