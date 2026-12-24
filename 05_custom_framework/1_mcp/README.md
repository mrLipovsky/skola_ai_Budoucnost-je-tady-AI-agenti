# MCP Tools Server — MCP v2

The tools the agents in [`../2_ai_framework`](../2_ai_framework) use, served over
the Model Context Protocol, revision **2026-07-28** ("MCP v2").

It is built with `MCPServer`, the high-level server of the official Python SDK
(`mcp` 2.x). That is the same API as the `2_mcpserver` folders in lesson
[`02_MCP/v2`](../../02_MCP/v2). No framework on top.

📖 https://modelcontextprotocol.io/specification/2026-07-28

## What MCP v2 changes here

| | MCP v1 (the old server) | MCP v2 (this server) |
|---|---|---|
| Server API | low-level `Server` + `@server.list_tools()` + `@server.call_tool()` + one big `if name == ...` | `MCPServer` + `add_tool(fn)`. The schema comes from the type hints |
| Transport | `StreamableHTTPSessionManager` + Starlette + uvicorn, wired by hand | `server.run(transport="streamable-http")` |
| Connection | `initialize` handshake, then a session | no handshake, no session: every request is one POST |
| A failed tool | returned the text `"Tool execution error: ..."` | raises `ToolError` → result with `isError: true` |
| Dependencies | `mcp`, `starlette`, `uvicorn`, `pydantic` | `mcp` (it brings Starlette and uvicorn) |

## Tools

| Tool | Input | What it does |
|---|---|---|
| `calculator` | `expression` | Evaluates a math expression. `^` means power, so `5^2` is 25 |
| `web_search` | `query`, `max_results=5`, `include_raw_content=false` | Web search with Tavily. Needs `TAVILY_API_KEY` |
| `read_file` | `path` | Reads a file from the workspace |
| `write_file` | `path`, `content` | Writes a file in the workspace. Creates missing folders |
| `list_files` | `directory="."` | Lists a workspace folder |
| `python_repl` | `code` | Runs Python in a separate process, in the workspace. `numpy`, `pandas`, `matplotlib` and `requests` are installed |
| `wolfram_alpha` | `query` | Asks the Wolfram Alpha LLM API. Needs `WOLFRAM_APP_ID` |

The names are the ones the examples and the prompts use. Do not rename them.

### The workspace

All file tools and `python_repl` work in **`workspace/`** next to `server.py`
(gitignored, created at start). A path like `report.txt` or `out/plot.png`
lands there. A path that leaves it (`../server.py`, `/etc/hosts`) gets an
error that tells the model to use a relative path. Set `MCP_WORKSPACE` to use
another folder.

`python_repl` is **not a sandbox**. It runs any code as your user. The
separate process only protects the server from a crash or an endless loop
(30 s limit).

### Errors

A tool raises `ToolError` (from `mcp.server.mcpserver.exceptions`) for a
failure it expects. The model then gets `isError: true` and the message:

```
Error executing tool read_file: file 'data.txt' does not exist. Call list_files to see what exists.
```

Any **other** exception counts as a crash. The model then sees only
`Error executing tool read_file`, without the reason, and the traceback goes
to the server log. This is the behavior of `mcp` 2.3.0.

## Files

```
1_mcp/
├── server.py            # MCPServer: registers the 7 tools, runs Streamable HTTP
├── pyproject.toml       # mcp==2.3.0 + the libraries the tools use
├── .env.example         # TAVILY_API_KEY, WOLFRAM_APP_ID
├── workspace/           # created at start, gitignored
└── tools/               # one plain async function per tool
    ├── calculator.py
    ├── file_operations.py   # read_file, write_file, list_files
    ├── python_repl.py
    ├── web_search.py
    ├── wolfram.py
    └── workspace.py         # the workspace folder and the path check
```

## Run it

```bash
uv sync
cp .env.example .env      # optional: the server also reads the keys from the shell
uv run python server.py
```

```
MCP tools server on http://127.0.0.1:8002/mcp
Workspace for files and python_repl: .../1_mcp/workspace
```

The server binds to `127.0.0.1`, so the SDK also turns on DNS rebinding
protection: it accepts only the Host headers `127.0.0.1` and `localhost`.

## Try it without an agent

Any MCP v2 client works. With the official client:

```python
import asyncio
from mcp.client import Client

async def main():
    async with Client("http://127.0.0.1:8002/mcp") as client:
        print(client.protocol_version)                      # 2026-07-28
        print([t.name for t in (await client.list_tools()).tools])
        result = await client.call_tool("calculator", {"expression": "pi * 5^2"})
        print(result.is_error, result.content[0].text)      # False Result: 78.539...

asyncio.run(main())
```

## Add a tool

1. Write an async function in `tools/`. Give each parameter a type and a
   `Field(description=...)`. The docstring becomes the tool description.
2. Raise `ToolError` for a failure the model can fix.
3. Add one line to `TOOLS` in `server.py`.
