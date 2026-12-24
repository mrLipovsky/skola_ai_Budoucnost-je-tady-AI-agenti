"""1.5 client — list prompts and render one."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        for p in await client.list_prompts():
            args = ", ".join(a.name for a in (p.arguments or []))
            print(f"- {p.name}({args}): {p.description}")

        rendered = await client.get_prompt("review_book", {"title": "Dune", "tone": "enthusiastic"})
        print("\nrendered:")
        for m in rendered.messages:
            print(f"  [{m.role}] {m.content.text}")


if __name__ == "__main__":
    asyncio.run(main())
