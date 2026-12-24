"""1.6 Context — FastMCP.

Context is how a tool reaches back into the MCP session: logging, progress,
reading resources, per-request state.

Access it with the CurrentContext() dependency (preferred since v2.14).
Dependency parameters are NOT part of the tool's public schema.

    ctx.sample()  ---  GONE.
    A stateless server cannot push a request to a live client. See chapter 6.3
    (MRTR) for the replacement, or just call an LLM API directly from here.
"""

import json

from fastmcp import FastMCP
from fastmcp.dependencies import CurrentContext
from fastmcp.server.context import Context

mcp = FastMCP("ctx-fastmcp")


@mcp.resource("library://config", mime_type="application/json")
def config() -> str:
    """Library settings."""
    return json.dumps({"name": "City Library", "open": "09:00-18:00"})


@mcp.tool
async def index_catalogue(count: int = 3, ctx: Context = CurrentContext()) -> str:
    """Pretend to index the catalogue, reporting progress as it goes."""
    await ctx.info(f"indexing {count} books")

    for i in range(count):
        await ctx.report_progress(progress=i + 1, total=count)

    # Tools can read the server's own resources.
    # read_resource() returns a ResourceResult -> .contents[i].content
    result = await ctx.read_resource("library://config")
    library = json.loads(result.contents[0].content)

    await ctx.info("done")
    return f"indexed {count} books for {library['name']}"


if __name__ == "__main__":
    mcp.run(show_banner=False)
