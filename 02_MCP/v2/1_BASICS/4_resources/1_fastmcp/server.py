"""1.4 Resources — FastMCP.

Resources are passive data the client READS by URI. Two kinds:
  - static   : a fixed URI            library://config
  - template : a URI with {params}    library://books/{book_id}
"""

import json

from fastmcp import FastMCP

mcp = FastMCP("res-fastmcp")

BOOKS = [
    {"id": "b1", "title": "Dune", "author": "Frank Herbert", "year": 1965},
    {"id": "b2", "title": "Neuromancer", "author": "William Gibson", "year": 1984},
    {"id": "b3", "title": "Snow Crash", "author": "Neal Stephenson", "year": 1992},
]


@mcp.resource("library://config", mime_type="application/json")
def config() -> str:
    """Library settings."""
    return json.dumps({"name": "City Library", "open": "09:00-18:00"})


@mcp.resource("library://books/{book_id}", mime_type="application/json")
def book(book_id: str) -> str:
    """One book, by id."""
    for b in BOOKS:
        if b["id"] == book_id:
            return json.dumps(b)
    raise ValueError(f"no such book: {book_id}")


if __name__ == "__main__":
    mcp.run(show_banner=False)
