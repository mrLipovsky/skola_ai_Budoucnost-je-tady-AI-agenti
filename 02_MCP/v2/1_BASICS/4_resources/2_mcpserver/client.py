"""1.4 client — official Client."""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(stdio_client(params)) as client:
        listed = await client.list_resources()
        print("static resources:")
        for r in listed.resources:
            print(f"  {r.uri}  ({r.mime_type})")

        tmpl = await client.list_resource_templates()
        print("templates:")
        for t in tmpl.resource_templates:
            print(f"  {t.uri_template}")

        # v2: list/read results carry cache hints.
        print("\nttl_ms:", listed.ttl_ms, "| cache_scope:", listed.cache_scope)

        cfg = await client.read_resource("library://config")
        print("config ->", cfg.contents[0].text)

        one = await client.read_resource("library://books/b3")
        print("book b3 ->", one.contents[0].text)


if __name__ == "__main__":
    asyncio.run(main())
