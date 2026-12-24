"""1.2 The server object — low-level.

Identity and capabilities are assembled by hand through
`create_initialization_options()` / `get_capabilities()`.

    uv run python server.py
"""

import asyncio

import mcp_types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

TOOLS = [
    types.Tool(
        name="ping",
        description="Return a liveness string.",
        inputSchema={"type": "object", "properties": {}},
    )
]


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def on_call_tool(ctx, params) -> types.CallToolResult:
    if params.name != "ping":
        raise ValueError(f"unknown tool: {params.name}")
    return types.CallToolResult(content=[types.TextContent(type="text", text="pong")])


server = Server(
    "library-lowlevel",
    version="1.0.0",
    instructions="A tiny library catalogue.",
    on_list_tools=on_list_tools,
    on_call_tool=on_call_tool,
)


async def main() -> None:
    async with stdio_server() as (read, write):
        # create_initialization_options() builds the identity + capability
        # payload that server/discover reports.
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
