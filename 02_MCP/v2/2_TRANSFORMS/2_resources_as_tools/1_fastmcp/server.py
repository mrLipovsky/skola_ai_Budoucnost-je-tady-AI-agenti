"""Resources as tools  (FastMCP 3.0.0+).

Many MCP clients support ONLY tools — they cannot call resources/list or
resources/read. This transform generates two tools that wrap them:

    list_resources()      -> JSON describing resources + templates
    read_resource(uri)    -> the contents

Both carry readOnlyHint=True, so clients like Cursor can auto-approve them.
Binary content is base64-encoded automatically.

⚠️ The transform takes a *server*, not a provider — the generated tools call
back through the server's middleware chain, so auth and rate limits still apply.
"""

import json

from fastmcp import FastMCP
from fastmcp.server.transforms import ResourcesAsTools

mcp = FastMCP("res-as-tools")

BOOKS = [
    {"id": "b1", "title": "Dune", "author": "Frank Herbert"},
    {"id": "b2", "title": "Neuromancer", "author": "William Gibson"},
]


@mcp.resource("library://config", mime_type="application/json")
def config() -> str:
    """Library settings."""
    return json.dumps({"name": "City Library"})


@mcp.resource("library://books/{book_id}", mime_type="application/json")
def book(book_id: str) -> str:
    """One book, by id."""
    for b in BOOKS:
        if b["id"] == book_id:
            return json.dumps(b)
    raise ValueError(f"no such book: {book_id}")


# Apply AFTER the components are registered.
mcp.add_transform(ResourcesAsTools(mcp))

if __name__ == "__main__":
    mcp.run(show_banner=False)
