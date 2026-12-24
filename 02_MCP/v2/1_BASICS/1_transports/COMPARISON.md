# 1.1 — Comparison

## What is the same

- The tools. `add` and `server_pid` are the same code on both transports.
- The messages. Both transports carry the same JSON-RPC 2.0, protocol
  `2026-07-28`.
- The output. All three APIs print the same lines; only the pids differ.

## What is different

### Server: pick the transport

```python
# FastMCP
mcp.run(transport="stdio")
mcp.run(transport="http", host="127.0.0.1", port=8001)

# MCPServer
server.run(transport="stdio")
server.run(transport="streamable-http", host="127.0.0.1", port=8002)

# low-level — you connect it yourself
async with stdio_server() as (read, write):
    await server.run(read, write, server.create_initialization_options())
uvicorn.run(server.streamable_http_app(), host="127.0.0.1", port=8003)
```

One transport, two names: FastMCP says `"http"`, MCPServer says
`"streamable-http"`. FastMCP also accepts `"streamable-http"`.

### Client: pick the transport

```python
# fastmcp.Client — it reads the argument
Client("server.py")                        # a .py path -> stdio
Client("http://127.0.0.1:8001/mcp")        # a URL      -> Streamable HTTP

# mcp.client.Client
Client(stdio_client(StdioServerParameters(command=sys.executable, args=["server.py"])))
Client("http://127.0.0.1:8002/mcp")

# ClientSession — both give the same (read, write) pair
async with stdio_client(params) as (read, write): ...
async with streamable_http_client(url) as (read, write): ...
```

### Mount into Starlette

```python
# FastMCP
mcp_app = mcp.http_app(path="/mcp")
Starlette(routes=[Mount("/api", app=mcp_app)], lifespan=mcp_app.lifespan)

# MCPServer and low-level — the same code
mcp_app = server.streamable_http_app()
Starlette(routes=[Mount("/api", app=mcp_app)],
          lifespan=lambda app: server.session_manager.run())
```

MCPServer and low-level share this code because `MCPServer.streamable_http_app()`
calls the low-level one.

For one extra route you do not need a mount: FastMCP has
`@mcp.custom_route(...)` and MCPServer has `@server.custom_route(...)`. Mount
when the MCP server goes into a web app that you already have.

## Cross-check: any client, any server, over HTTP

`run_tests.py` starts all three servers with `--http` and calls `add` from all
three clients. All 9 combinations return `5`. Lesson 1.0 does the same over
stdio.

| Client ↓ / Server → | FastMCP | MCPServer | low-level |
|---|---|---|---|
| `fastmcp.Client` | ✅ | ✅ | ✅ |
| `mcp.client.Client` | ✅ | ✅ | ✅ |
| `ClientSession` | ✅ | ✅ | ✅ |

## Cost

Code lines, without docstrings, comments and blank lines:

| | server | client_stdio | client_http | app |
|---|---|---|---|---|
| 1_fastmcp | 17 | 17 | 18 | 17 |
| 2_mcpserver | 17 | 19 | 18 | 17 |
| 3_lowlevel | 50 | 25 | 25 | 17 |

## Which to pick

- **stdio** — a local tool for one user. The host (Claude Desktop, an IDE)
  starts it and owns its lifetime. No port, no auth.
- **Streamable HTTP** — a server that many clients share, or that runs on
  another machine. Anything that needs auth (chapter 5).
- **Mount** — the MCP server goes into a web app that you already run.
