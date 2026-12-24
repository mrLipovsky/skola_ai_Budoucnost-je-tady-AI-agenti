"""1.3 Tools — official MCPServer.

Same ergonomics as FastMCP. Differences to notice:
  - the decorator is CALLED: @server.tool()
  - `structured_output=` controls structured vs unstructured output
  - there is NO `auth=` parameter (see chapter 5.2)
"""

from mcp.server import MCPServer
from pydantic import BaseModel

server = MCPServer("books-mcpserver")

BOOKS = [
    {"id": "b1", "title": "Dune", "author": "Frank Herbert", "year": 1965},
    {"id": "b2", "title": "Neuromancer", "author": "William Gibson", "year": 1984},
    {"id": "b3", "title": "Snow Crash", "author": "Neal Stephenson", "year": 1992},
]


class Book(BaseModel):
    """A catalogue entry."""

    id: str
    title: str
    author: str
    year: int


@server.tool(annotations={"readOnlyHint": True})
def search_books(query: str) -> list[Book]:
    """Search the catalogue by title or author."""
    q = query.lower()
    return [
        Book(**b) for b in BOOKS if q in b["title"].lower() or q in b["author"].lower()
    ]


@server.tool(annotations={"readOnlyHint": True})
def get_book(book_id: str) -> Book:
    """Fetch one book by id. Raises if the id is unknown."""
    for b in BOOKS:
        if b["id"] == book_id:
            return Book(**b)
    raise ValueError(f"no such book: {book_id}")


if __name__ == "__main__":
    server.run(transport="stdio")
