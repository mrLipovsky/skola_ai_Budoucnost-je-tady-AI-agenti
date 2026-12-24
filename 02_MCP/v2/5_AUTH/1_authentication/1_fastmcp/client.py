"""5.1 client — with a token, and without one."""

import asyncio

from fastmcp import Client
from keys import AUDIENCE, ISSUER, load_or_create

URL = "http://127.0.0.1:8030/mcp"


async def main() -> None:
    pair = load_or_create()
    token = pair.create_token(
        subject="alice",
        issuer=ISSUER,
        audience=AUDIENCE,
        scopes=["read"],
    )

    print("--- with a valid token ---")
    async with Client(URL, auth=token) as client:
        print("whoami    ->", (await client.call_tool("whoami", {})).content[0].text)
        print("list_books->", (await client.call_tool("list_books", {})).content[0].text)

    print("\n--- with no token ---")
    try:
        async with Client(URL) as client:
            await client.call_tool("list_books", {})
            print("unexpectedly succeeded")
    except Exception as e:
        print("refused:", type(e).__name__, str(e)[:120])


if __name__ == "__main__":
    asyncio.run(main())
