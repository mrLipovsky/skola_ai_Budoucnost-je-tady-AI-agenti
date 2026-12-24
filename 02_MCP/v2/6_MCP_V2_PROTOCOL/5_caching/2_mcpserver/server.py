"""6.5 Caching — ttlMs / cacheScope  (new in 2026-07-28).

Every result from a CACHEABLE method now carries two fields:

    ttlMs      how long a client may treat it as fresh (0 = immediately stale)
    cacheScope "private" (per-user) or "public" (shared intermediaries may cache)

Cacheable methods:
    tools/list, prompts/list, resources/list, resources/read,
    resources/templates/list, server/discover

These complement listChanged notifications: the notification says "something
changed NOW", the TTL says "you may skip asking for a while".

Set defaults per method with `cache_hints=`.
"""

import json

from mcp.server import CacheHint, MCPServer

server = MCPServer(
    "caching-demo",
    instructions="Demonstrates ttlMs / cacheScope.",
    cache_hints={
        # The tool catalogue rarely changes and is identical for everyone.
        "tools/list": CacheHint(ttl_ms=300_000, scope="public"),
        # Templates likewise.
        "resources/templates/list": CacheHint(ttl_ms=300_000, scope="public"),
        # Resource CONTENT here is user-specific: cache briefly, never shared.
        "resources/read": CacheHint(ttl_ms=5_000, scope="private"),
        # discover is stable identity information.
        "server/discover": CacheHint(ttl_ms=3_600_000, scope="public"),
    },
)


@server.tool()
def ping() -> str:
    """Liveness check."""
    return "pong"


@server.resource("library://config", mime_type="application/json")
def config() -> str:
    """Library settings."""
    return json.dumps({"name": "City Library"})


if __name__ == "__main__":
    server.run(transport="stdio")
