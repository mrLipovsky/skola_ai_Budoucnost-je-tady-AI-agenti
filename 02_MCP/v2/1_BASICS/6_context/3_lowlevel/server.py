"""1.6 Context — low-level.

There is no Context object at all. Handlers receive a `ServerRequestContext`,
which exposes the request metadata but no conveniences: no ctx.info(),
no ctx.report_progress(), no ctx.read_resource().

Anything you want, you send yourself through ctx.session.
"""

import asyncio

import mcp_types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

TOOLS = [
    types.Tool(
        name="index_catalogue",
        description="Pretend to index the catalogue, reporting progress.",
        inputSchema={
            "type": "object",
            "properties": {"count": {"type": "integer", "default": 3}},
        },
    )
]


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def on_call_tool(ctx, params) -> types.CallToolResult:
    if params.name != "index_catalogue":
        raise ValueError(f"unknown tool: {params.name}")

    count = (params.arguments or {}).get("count", 3)

    # Progress notifications are sent by hand, and only if the client
    # supplied a progress token in _meta.
    # NOTE: params.meta is a TypedDict, not an object -> use .get(), not getattr.
    token = params.meta.get("progress_token") if params.meta else None
    if token is not None:
        for i in range(count):
            await ctx.session.send_progress_notification(
                progress_token=token, progress=i + 1, total=count
            )

    return types.CallToolResult(
        content=[
            types.TextContent(type="text", text=f"indexed {count} books (protocol {ctx.protocol_version})")
        ]
    )


server = Server(
    "ctx-lowlevel", on_list_tools=on_list_tools, on_call_tool=on_call_tool
)


async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
