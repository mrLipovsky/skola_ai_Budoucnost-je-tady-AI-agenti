"""6.2 client — call server/discover explicitly and print everything it returns."""

import asyncio
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["server.py"])

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            # THE call. No initialize(), no notifications/initialized.
            discovered = await session.discover()

            print("=== server/discover ===")
            print("supportedVersions:", discovered.supported_versions)
            print("capabilities:", discovered.capabilities)
            print("instructions:", discovered.instructions)
            # DiscoverResult is itself cacheable — note ttlMs / cacheScope.
            print("ttl_ms:", discovered.ttl_ms, "| cache_scope:", discovered.cache_scope)

            # adopt() picks a version and records capabilities for later calls.
            session.adopt(discovered)
            print("\nnegotiated:", session.protocol_version)

            r = await session.call_tool("echo", {"text": "hello"})
            print("echo ->", r.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
