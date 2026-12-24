"""5.2 Authorization — official MCPServer.

⚠️ THE POINT OF THIS FILE IS WHAT IS MISSING.

`@server.tool()` accepts:
    name, title, description, annotations, icons, meta, structured_output

There is NO `auth=` parameter. The official SDK has no per-component
authorization. Your only built-in lever is transport-level and SERVER-WIDE:

    from mcp.server.auth.middleware.bearer_auth import RequireAuthMiddleware
    RequireAuthMiddleware(app, required_scopes=["read"])

That is all-or-nothing for the entire server. To get per-tool behaviour you
must check inside each tool body, as below — and note what that costs you:
the tool still APPEARS in tools/list for everyone. You get access control,
but not visibility control.

Run this file to see the check happen inside the function:
    uv run python server.py
"""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context

server = MCPServer("scoped-mcpserver")


def require(ctx: Context, scope: str) -> None:
    """Hand-rolled per-tool scope check.

    In a real deployment the scopes come from the verified token; here we read
    a header so the lesson runs without an identity provider.
    """
    headers = ctx.headers or {}
    granted = (headers.get("x-demo-scopes") or "").split()
    if scope not in granted:
        raise ValueError(f"missing required scope: {scope}")


@server.tool()
def list_books(ctx: Context) -> list[str]:
    """Anyone."""
    return ["Dune", "Neuromancer"]


@server.tool()
def add_book(title: str, ctx: Context) -> str:
    """Requires 'write' — enforced by hand, INSIDE the body."""
    require(ctx, "write")
    return f"added {title}"


@server.tool()
def purge_catalogue(ctx: Context) -> str:
    """Requires 'admin' — enforced by hand, INSIDE the body."""
    require(ctx, "admin")
    return "catalogue purged"


if __name__ == "__main__":
    server.run(transport="streamable-http", host="127.0.0.1", port=8032)
