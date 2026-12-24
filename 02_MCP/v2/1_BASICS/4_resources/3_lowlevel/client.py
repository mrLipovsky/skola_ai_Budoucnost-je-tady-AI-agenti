"""1.4 client — ClientSession."""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            session.adopt(await session.discover())

            listed = await session.list_resources()
            print("static resources:")
            for r in listed.resources:
                print(f"  {r.uri}  ({r.mime_type})")

            tmpl = await session.list_resource_templates()
            print("templates:")
            for t in tmpl.resource_templates:
                print(f"  {t.uri_template}")

            cfg = await session.read_resource("library://config")
            print("\nconfig ->", cfg.contents[0].text)

            one = await session.read_resource("library://books/b3")
            print("book b3 ->", one.contents[0].text)


if __name__ == "__main__":
    asyncio.run(main())
