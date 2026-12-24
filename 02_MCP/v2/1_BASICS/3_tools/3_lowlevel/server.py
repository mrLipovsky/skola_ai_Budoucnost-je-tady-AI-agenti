"""1.3 Tools — low-level.

No introspection: you write both schemas and the dispatch table yourself.
Compare the length of this file with the other two.
"""

import asyncio
import json

import mcp_types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

BOOKS = [
    {"id": "b1", "title": "Dune", "author": "Frank Herbert", "year": 1965},
    {"id": "b2", "title": "Neuromancer", "author": "William Gibson", "year": 1984},
    {"id": "b3", "title": "Snow Crash", "author": "Neal Stephenson", "year": 1992},
]

BOOK_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "title": {"type": "string"},
        "author": {"type": "string"},
        "year": {"type": "integer"},
    },
    "required": ["id", "title", "author", "year"],
}

TOOLS = [
    types.Tool(
        name="search_books",
        description="Search the catalogue by title or author.",
        inputSchema={
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
        outputSchema={
            "type": "object",
            "properties": {"result": {"type": "array", "items": BOOK_SCHEMA}},
            "required": ["result"],
        },
        annotations=types.ToolAnnotations(readOnlyHint=True),
    ),
    types.Tool(
        name="get_book",
        description="Fetch one book by id. Raises if the id is unknown.",
        inputSchema={
            "type": "object",
            "properties": {"book_id": {"type": "string"}},
            "required": ["book_id"],
        },
        outputSchema=BOOK_SCHEMA,
        annotations=types.ToolAnnotations(readOnlyHint=True),
    ),
]


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def on_call_tool(ctx, params) -> types.CallToolResult:
    args = params.arguments or {}

    if params.name == "search_books":
        q = args["query"].lower()
        hits = [
            b for b in BOOKS if q in b["title"].lower() or q in b["author"].lower()
        ]
        payload = {"result": hits}
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(payload))],
            structuredContent=payload,
        )

    if params.name == "get_book":
        for b in BOOKS:
            if b["id"] == args["book_id"]:
                return types.CallToolResult(
                    content=[types.TextContent(type="text", text=json.dumps(b))],
                    structuredContent=b,
                )
        # Tool-level failure: isError=True, NOT a raised exception.
        return types.CallToolResult(
            content=[
                types.TextContent(type="text", text=f"no such book: {args['book_id']}")
            ],
            isError=True,
        )

    raise ValueError(f"unknown tool: {params.name}")


server = Server(
    "books-lowlevel", on_list_tools=on_list_tools, on_call_tool=on_call_tool
)


async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
