"""Inspect what a skills provider actually exposes over MCP."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        tools = await client.list_tools()
        print("tools:")
        for t in tools:
            print(f"  - {t.name}: {(t.description or '')[:70]}")

        resources = await client.list_resources()
        print("resources:")
        for r in resources:
            print(f"  - {r.uri}")

        prompts = await client.list_prompts()
        print("prompts:")
        for p in prompts:
            print(f"  - {p.name}: {(p.description or '')[:70]}")

        # NOTE: SkillsDirectoryProvider exposes skills as RESOURCES
        # (skill://<name>/SKILL.md plus a skill://<name>/_manifest),
        # not as tools or prompts. Read one to get the instructions.
        body = await client.read_resource("skill://book-review/SKILL.md")
        print("\nskill://book-review/SKILL.md ->")
        print("  " + body[0].text[:350].replace("\n", "\n  "))

        manifest = await client.read_resource("skill://book-review/_manifest")
        print("\nskill://book-review/_manifest ->")
        print("  " + manifest[0].text[:300].replace("\n", "\n  "))


if __name__ == "__main__":
    asyncio.run(main())
