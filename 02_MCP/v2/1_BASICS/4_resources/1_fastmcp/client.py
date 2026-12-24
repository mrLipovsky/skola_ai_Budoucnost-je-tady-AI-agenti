"""1.4 client — list and read resources."""

import asyncio

from fastmcp import Client


async def main() -> None:
    async with Client("server.py") as client:
        print("static resources:")
        for r in await client.list_resources():
            print(f"  {r.uri}  ({r.mime_type})")

        print("templates:")
        for t in await client.list_resource_templates():
            print(f"  {t.uri_template}")

        cfg = await client.read_resource("library://config")
        print("\nconfig ->", cfg[0].text)

        one = await client.read_resource("library://books/b3")
        print("book b3 ->", one[0].text)


if __name__ == "__main__":
    asyncio.run(main())
