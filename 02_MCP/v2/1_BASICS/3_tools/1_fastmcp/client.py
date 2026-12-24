"""1.3 client — list tools, inspect schemas, trigger an error."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        for t in await client.list_tools():
            # NOTE: mcp 2.0.0 renamed the camelCase fields to snake_case.
            # `.readOnlyHint` still works but emits a deprecation warning.
            ro = (t.annotations.read_only_hint if t.annotations else None)
            print(f"- {t.name}: {t.description} (readOnly={ro})")

        found = await client.call_tool("search_books", {"query": "gibson"})
        print("\nsearch 'gibson' ->", found.data)

        one = await client.call_tool("get_book", {"book_id": "b1"})
        print("get_book b1 ->", one.data)

        # Errors come back as a failed result, not an exception on the wire.
        bad = await client.call_tool("get_book", {"book_id": "nope"}, raise_on_error=False)
        print("get_book nope -> is_error:", bad.is_error, "|", bad.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
