"""5.2 Authorization — FastMCP, PER-COMPONENT scopes.

This is the sharpest difference between the three APIs in the whole course.

FastMCP puts an `auth=` check on the component itself:

    @mcp.tool(auth=require_scopes("admin"))

and that controls BOTH:
  * visibility — the tool vanishes from tools/list for unauthorized callers
  * access     — a direct call returns not-found, not "denied"
                 (denying by name would leak that the tool exists)

The official MCPServer has NO per-tool auth at all. See ../2_mcpserver/.

    uv run python server.py     # http://127.0.0.1:8031/mcp
"""

from fastmcp import FastMCP
from fastmcp.server.auth import require_scopes
from fastmcp.server.auth.providers.jwt import JWTVerifier
from keys import AUDIENCE, ISSUER, load_or_create

pair = load_or_create()
auth = JWTVerifier(public_key=pair.public_key, issuer=ISSUER, audience=AUDIENCE)

mcp = FastMCP("scoped-library", auth=auth)


@mcp.tool
def list_books() -> list[str]:
    """Anyone with a valid token."""
    return ["Dune", "Neuromancer"]


@mcp.tool(auth=require_scopes("write"))
def add_book(title: str) -> str:
    """Requires the 'write' scope."""
    return f"added {title}"


@mcp.tool(auth=require_scopes("admin"))
def purge_catalogue() -> str:
    """Requires the 'admin' scope."""
    return "catalogue purged"


# Multiple scopes are AND-ed.
@mcp.tool(auth=require_scopes("admin", "write"))
def rebuild_index() -> str:
    """Requires BOTH 'admin' and 'write'."""
    return "index rebuilt"


# Resources and prompts take the same parameter.
@mcp.resource("library://secrets", auth=require_scopes("admin"))
def secrets() -> str:
    """Admin-only resource."""
    return "the safe code is 1234"


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8031, show_banner=False)
