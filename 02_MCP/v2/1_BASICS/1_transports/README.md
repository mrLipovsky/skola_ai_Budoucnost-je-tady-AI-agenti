# 1.1 — Transports: stdio and Streamable HTTP

How a client reaches a server. The same server runs over both transports, in
all three APIs. The tools never change — only the `run()` call does.

Successor to `Version_2/2_MCP/3_STREAMABLE_HTTP`, and the replacement for
`Version_2/2_MCP/2_SSE-OBSOLETE`. (Lesson 1.0 is the successor to
`Version_2/2_MCP/1_STDIO`.)

📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http
📖 https://gofastmcp.com/servers/server

## The two transports

| | stdio | Streamable HTTP |
|---|---|---|
| Who starts the server | the client, as a child process | you, before any client |
| The client needs | a command: `python server.py` | a URL: `http://127.0.0.1:8001/mcp` |
| The pipe | the server's stdin and stdout | `POST /mcp` |
| Clients per server process | one | many |
| Use it for | local tools: files, a local browser | remote or shared servers |
| Auth | none — it is your own process | `Authorization: Bearer …` (chapter 5) |

## Files

Each API folder has the same four files:

| File | What it does |
|---|---|
| `server.py` | two tools, `add` and `server_pid`. `--http` picks Streamable HTTP |
| `client_stdio.py` | starts `server.py` itself and talks over stdin/stdout |
| `client_http.py` | connects to a server that already runs |
| `app.py` | mounts the same server in a Starlette app, beside `/healthz` |

| API | `server.py --http` | `app.py` |
|---|---|---|
| `1_fastmcp` | `:8001/mcp` | `:8004/api/mcp` |
| `2_mcpserver` | `:8002/mcp` | `:8005/api/mcp` |
| `3_lowlevel` | `:8003/mcp` | `:8006/api/mcp` |

## Run it

```bash
cd 1_fastmcp && uv sync

# stdio — one command. The client starts the server.
uv run python client_stdio.py

# Streamable HTTP — two terminals. You start the server.
uv run python server.py --http        # terminal 1
uv run python client_http.py          # terminal 2

# Mounted in your own Starlette app — two terminals.
uv run python app.py                                          # terminal 1
uv run python client_http.py http://127.0.0.1:8004/api/mcp    # terminal 2
curl http://127.0.0.1:8004/healthz                            # -> ok
```

Expected output (the pids change on every run):

```
# client_stdio.py
transport: stdio (the client spawns python server.py)
tools: ['add', 'server_pid']
add(2, 3) = 5
client A -> server pid 15584
client B -> server pid 15588
same server process: False

# client_http.py
transport: Streamable HTTP http://127.0.0.1:8001/mcp
tools: ['add', 'server_pid']
add(2, 3) = 5
client A -> server pid 15593
client B -> server pid 15593
same server process: True
```

## Notice

- **`server_pid` is the lesson.** Over stdio, two clients start two server
  processes. Over HTTP, two clients reach one. So a global variable in your
  server is private to one client over stdio, and shared by all clients over
  HTTP.
- **In a stdio server, stdout is the wire.** One `print()` to stdout breaks
  the stream. Log to stderr. The client passes the server's stderr through to
  your terminal: that is why `1_fastmcp/client_stdio.py` shows two
  `Starting MCP server` lines — one for each server process.
- **The client code barely changes.** In the low-level API you see why:
  `stdio_client()` and `streamable_http_client()` both give the same
  `(read, write)` stream pair to `ClientSession`.
- **A mount needs the lifespan.** Starlette does not run a mounted app's
  lifespan. Remove the `lifespan=` line in `app.py`, and every MCP request
  fails with `RuntimeError: Task group is not initialized. Make sure to use run().`
- **SSE is deprecated.** HTTP+SSE was the 2024 transport
  (`Version_2/2_MCP/2_SSE-OBSOLETE`). Use Streamable HTTP.

See [`COMPARISON.md`](./COMPARISON.md).

**Next:** [1.2 The server object](../2_server/)
