"""Hello-world MCP server — official SDK, LOW-LEVEL API.

    pip/uv package : mcp==2.0.0
    import         : from mcp.server import Server

Everything the decorators hide is visible here: you declare the tool schema
yourself and dispatch on the tool name yourself.

NOTE (changed in mcp 2.0.0): the old decorator style is GONE.

    Version_2:   @server.list_tools()
                 async def list_tools(): ...

    Version_3:   Server("name", on_list_tools=..., on_call_tool=...)

Run directly (stdio):   uv run python server.py
Driven by the client:   uv run python client.py
"""

import asyncio

import mcp_types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

# You write the JSON Schema by hand — no type-hint introspection here.
TOOLS = [
    types.Tool(
        name="add",
        description="Add two numbers.",
        inputSchema={
            "type": "object",
            "properties": {
                "a": {"type": "integer"},
                "b": {"type": "integer"},
            },
            "required": ["a", "b"],
        },
    )
]


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def on_call_tool(ctx, params) -> types.CallToolResult:
    # Dispatch is yours to write.
    if params.name != "add":
        raise ValueError(f"unknown tool: {params.name}")

    args = params.arguments or {}
    total = args["a"] + args["b"]

    return types.CallToolResult(
        content=[types.TextContent(type="text", text=str(total))]
    )


server = Server(
    "hello-lowlevel",
    on_list_tools=on_list_tools,
    on_call_tool=on_call_tool,
)


async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
