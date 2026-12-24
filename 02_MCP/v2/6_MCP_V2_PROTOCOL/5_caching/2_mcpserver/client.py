"""6.5 client — read the cache hints off every cacheable result.

A real client would key a cache on (method, params) and skip the round trip
until ttlMs expires. Deterministic tools/list ordering (also new in
2026-07-28) is what makes that cache — and the LLM prompt cache — actually hit.
"""

import asyncio
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client


def show(label: str, result) -> None:
    ttl = result.ttl_ms
    scope = result.cache_scope
    human = "always stale" if not ttl else f"{ttl / 1000:.0f}s"
    print(f"  {label:28} ttl_ms={ttl:<10} scope={scope:<8} ({human})")


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with Client(stdio_client(params)) as client:
        print("cache hints per method:")
        show("tools/list", await client.list_tools())
        show("resources/list", await client.list_resources())
        show("resources/templates/list", await client.list_resource_templates())
        show("resources/read", await client.read_resource("library://config"))

        print()
        print("note: tools/call is NOT cacheable — it has side effects.")
        r = await client.call_tool("ping", {})
        print("  ping ->", r.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
