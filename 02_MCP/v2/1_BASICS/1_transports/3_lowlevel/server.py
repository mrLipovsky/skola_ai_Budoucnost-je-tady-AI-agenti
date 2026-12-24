"""1.1 Transports — low-level.

One server, two transports. The handlers do not change. What changes is how
you connect them to the outside world:

    stdio  — you wire the stdin/stdout streams to `server.run()` yourself
    HTTP   — `streamable_http_app()` gives a Starlette app; you pick the
             ASGI server (uvicorn here)

    uv run python server.py            # stdio: a client starts this process
    uv run python server.py --http     # Streamable HTTP: http://127.0.0.1:8003/mcp
"""

import asyncio
import os
import sys

import mcp_types as types
import uvicorn
from mcp.server import Server
from mcp.server.stdio import stdio_server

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
    ),
    types.Tool(
        name="server_pid",
        description="Return the process id of the server that answers.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def on_call_tool(ctx, params) -> types.CallToolResult:
    args = params.arguments or {}
    if params.name == "add":
        text = str(args["a"] + args["b"])
    elif params.name == "server_pid":
        text = str(os.getpid())
    else:
        raise ValueError(f"unknown tool: {params.name}")
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)])


server = Server(
    "transports-lowlevel",
    on_list_tools=on_list_tools,
    on_call_tool=on_call_tool,
)


async def run_stdio() -> None:
    # stdin/stdout ARE the connection: never print() to stdout here.
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    if "--http" in sys.argv:
        # A long-running process. Clients connect to its URL.
        uvicorn.run(server.streamable_http_app(), host="127.0.0.1", port=8003, log_level="warning")
    else:
        asyncio.run(run_stdio())
