"""1.3 client — ClientSession."""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())

            listed = await session.list_tools()
            for t in listed.tools:
                ro = (t.annotations.read_only_hint if t.annotations else None)
                print(f"- {t.name}: {t.description} (readOnly={ro})")

            found = await session.call_tool("search_books", {"query": "gibson"})
            print("\nsearch 'gibson' ->", found.structured_content)

            one = await session.call_tool("get_book", {"book_id": "b1"})
            print("get_book b1 ->", one.structured_content)

            bad = await session.call_tool("get_book", {"book_id": "nope"})
            print("get_book nope -> is_error:", bad.is_error, "|", bad.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
