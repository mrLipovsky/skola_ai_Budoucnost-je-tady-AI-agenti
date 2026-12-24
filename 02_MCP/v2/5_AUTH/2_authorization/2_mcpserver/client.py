"""5.2 client — showing what MCPServer cannot do.

Every caller sees EVERY tool, whatever their scopes. Only the call fails.
Compare with ../1_fastmcp/, where the tool list itself changes.
"""

import asyncio

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

URL = "http://127.0.0.1:8032/mcp"


async def as_user(label: str, scopes: str) -> None:
    # NOTE: streamable_http_client() takes no `headers=` argument. Custom
    # headers go on an httpx client you pass in via `http_client=`.
    async with httpx2.AsyncClient(headers={"x-demo-scopes": scopes}) as http:
        transport = streamable_http_client(URL, http_client=http)
        async with Client(transport) as client:
            listed = await client.list_tools()
            print(f"\n{label} (scopes='{scopes}')")
            print("  sees tools:", sorted(t.name for t in listed.tools))

            for tool in ("list_books", "add_book", "purge_catalogue"):
                args = {"title": "Ubik"} if tool == "add_book" else {}
                r = await client.call_tool(tool, args)
                status = "ERROR" if r.is_error else "ok"
                print(f"  {tool:16} -> {status}: {r.content[0].text[:60]}")


async def main() -> None:
    await as_user("reader", "read")
    await as_user("editor", "read write")
    await as_user("admin", "read write admin")


if __name__ == "__main__":
    asyncio.run(main())
