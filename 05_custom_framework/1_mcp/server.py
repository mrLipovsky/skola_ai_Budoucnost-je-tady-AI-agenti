"""MCP tools server for the custom agent framework — MCP v2 (2026-07-28).

Built with `MCPServer`, the high-level server of the official SDK (`mcp` 2.x),
the same API as lesson 02_MCP/v2, folders `2_mcpserver`.

    uv run python server.py      # Streamable HTTP on http://127.0.0.1:8002/mcp

MCP v2 is stateless: there is no initialize handshake and no session id. Every
request is one HTTP POST, so many agents can share this one process.

The tools are plain async functions in tools/. The SDK builds each input
schema from the type hints, and the `Field(description=...)` text lands in
that schema. A tool that raises `ToolError` gives a result with
`isError: true` and the message, so the model reads it and can try again.
Any other exception counts as a crash: the model sees only
"Error executing tool <name>", and the traceback goes to this server's log.
"""

import logging

from dotenv import load_dotenv
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from tools.calculator import calculate
from tools.file_operations import list_files, read_file, write_file
from tools.python_repl import execute_python
from tools.web_search import web_search
from tools.wolfram import wolfram_query
from tools.workspace import ensure_workspace

load_dotenv()  # TAVILY_API_KEY and WOLFRAM_APP_ID, from .env or the shell
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

HOST = "127.0.0.1"
PORT = 8002

server = MCPServer(
    "mcp-tools-server",
    instructions="Tools for AI agents: math, web search, files in one workspace folder, Python, Wolfram Alpha.",
)

READ_ONLY = ToolAnnotations(read_only_hint=True)
OPEN_WORLD = ToolAnnotations(read_only_hint=True, open_world_hint=True)

# name = what the model calls. The examples and the prompts use these names.
# structured_output=False: the tools return text for a model to read, so no
# outputSchema and no {"result": ...} wrapper.
TOOLS = [
    ("calculator", calculate, READ_ONLY),
    ("web_search", web_search, OPEN_WORLD),
    ("read_file", read_file, READ_ONLY),
    ("write_file", write_file, None),
    ("list_files", list_files, READ_ONLY),
    ("python_repl", execute_python, None),
    ("wolfram_alpha", wolfram_query, OPEN_WORLD),
]

for name, fn, annotations in TOOLS:
    server.add_tool(fn, name=name, annotations=annotations, structured_output=False)


if __name__ == "__main__":
    workspace = ensure_workspace()
    print(f"MCP tools server on http://{HOST}:{PORT}/mcp")
    print(f"Workspace for files and python_repl: {workspace}")
    # Bound to 127.0.0.1, the SDK also turns on DNS rebinding protection:
    # it accepts only the Host headers 127.0.0.1 and localhost.
    server.run(transport="streamable-http", host=HOST, port=PORT)
