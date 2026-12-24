"""1.4 Resources — low-level.

Three separate handlers, and YOU parse the template URI yourself.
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

CONFIG = {"name": "City Library", "open": "09:00-18:00"}


async def on_list_resources(ctx, params) -> types.ListResourcesResult:
    return types.ListResourcesResult(
        resources=[
            types.Resource(
                uri="library://config",
                name="config",
                description="Library settings.",
                mimeType="application/json",
            )
        ]
    )


async def on_list_resource_templates(ctx, params) -> types.ListResourceTemplatesResult:
    return types.ListResourceTemplatesResult(
        resourceTemplates=[
            types.ResourceTemplate(
                uriTemplate="library://books/{book_id}",
                name="book",
                description="One book, by id.",
                mimeType="application/json",
            )
        ]
    )


async def on_read_resource(ctx, params) -> types.ReadResourceResult:
    uri = str(params.uri)

    if uri == "library://config":
        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=uri, mimeType="application/json", text=json.dumps(CONFIG)
                )
            ]
        )

    # Template matching is manual — the decorators do this for you.
    prefix = "library://books/"
    if uri.startswith(prefix):
        book_id = uri[len(prefix) :]
        for b in BOOKS:
            if b["id"] == book_id:
                return types.ReadResourceResult(
                    contents=[
                        types.TextResourceContents(
                            uri=uri, mimeType="application/json", text=json.dumps(b)
                        )
                    ]
                )

    raise ValueError(f"resource not found: {uri}")


server = Server(
    "res-lowlevel",
    on_list_resources=on_list_resources,
    on_list_resource_templates=on_list_resource_templates,
    on_read_resource=on_read_resource,
)


async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
