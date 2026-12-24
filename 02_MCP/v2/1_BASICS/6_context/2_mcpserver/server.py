"""1.6 Context — official MCPServer.

Context arrives via a plain TYPE HINT (no dependency object).
It carries the 2026-07-28 surface FastMCP's context does not expose directly:
`input_responses`, `request_state`, `client_capabilities`, `protocol_version`.

There is no ctx.sample() here either — for the same reason.
"""

import json
import sys

from mcp.server import MCPServer
from mcp.server.mcpserver import Context

server = MCPServer("ctx-mcpserver")


@server.resource("library://config", mime_type="application/json")
def config() -> str:
    """Library settings."""
    return json.dumps({"name": "City Library", "open": "09:00-18:00"})


@server.tool()
async def index_catalogue(ctx: Context, count: int = 3) -> str:
    """Pretend to index the catalogue, reporting progress as it goes."""
    # ⚠️ EXPECTED WARNING when you run this:
    #     MCPDeprecationWarning: The logging capability is deprecated
    #     as of 2026-07-28 (SEP-2577).
    #
    # ctx.info()/debug()/warning()/error() send notifications/message, which
    # the spec deprecated. They still work (12-month window) and we keep one
    # here ON PURPOSE so you see the warning yourself.
    await ctx.info(f"indexing {count} books")

    # The recommended replacement for stdio servers: just write to stderr.
    # stdout is the JSON-RPC channel — never print() to it from a stdio server.
    print(f"[stderr] indexing {count} books", file=sys.stderr)

    # Progress is NOT deprecated — it stays the right way to report advancement.
    for i in range(count):
        await ctx.report_progress(progress=i + 1, total=count)

    contents = await ctx.read_resource("library://config")
    library = json.loads(list(contents)[0].content)

    print(f"[stderr] protocol={ctx.protocol_version}", file=sys.stderr)

    return f"indexed {count} books for {library['name']}"


if __name__ == "__main__":
    server.run(transport="stdio")
