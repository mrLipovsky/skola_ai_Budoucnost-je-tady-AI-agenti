"""5.2 client — the same server seen through three different tokens.

Watch the TOOL LIST change, not just the error messages. That is the point:
authorization filters visibility, so an unauthorized caller cannot even tell
the tool exists.
"""

import asyncio

from fastmcp import Client
from keys import AUDIENCE, ISSUER, load_or_create

URL = "http://127.0.0.1:8031/mcp"


async def as_user(label: str, scopes: list[str]) -> None:
    pair = load_or_create()
    token = pair.create_token(
        subject=label, issuer=ISSUER, audience=AUDIENCE, scopes=scopes
    )

    async with Client(URL, auth=token) as client:
        tools = sorted(t.name for t in await client.list_tools())
        resources = sorted(str(r.uri) for r in await client.list_resources())
        print(f"\n{label} (scopes={scopes})")
        print("  sees tools:    ", tools)
        print("  sees resources:", resources)

        for tool in ("list_books", "add_book", "purge_catalogue"):
            args = {"title": "Ubik"} if tool == "add_book" else {}
            try:
                r = await client.call_tool(tool, args)
                print(f"  {tool:16} -> {r.content[0].text}")
            except Exception as e:
                print(f"  {tool:16} -> refused ({type(e).__name__})")


async def main() -> None:
    await as_user("reader", ["read"])
    await as_user("editor", ["read", "write"])
    await as_user("admin", ["read", "write", "admin"])


if __name__ == "__main__":
    asyncio.run(main())
