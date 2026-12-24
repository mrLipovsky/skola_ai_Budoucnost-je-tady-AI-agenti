"""1.3 Tools — FastMCP.

Type hints become the JSON Schema. The docstring becomes the description.
Annotations tell the client how the tool behaves.
"""

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel

mcp = FastMCP("books-fastmcp")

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


@mcp.tool(annotations={"readOnlyHint": True})
def search_books(query: str) -> list[Book]:
    """Search the catalogue by title or author."""
    q = query.lower()
    return [
        Book(**b) for b in BOOKS if q in b["title"].lower() or q in b["author"].lower()
    ]


@mcp.tool(annotations={"readOnlyHint": True})
def get_book(book_id: str) -> Book:
    """Fetch one book by id. Raises if the id is unknown."""
    for b in BOOKS:
        if b["id"] == book_id:
            return Book(**b)
    # ToolError text is always sent to the client, even when
    # mask_error_details=True hides ordinary exceptions.
    raise ToolError(f"no such book: {book_id}")


if __name__ == "__main__":
    mcp.run(show_banner=False)
