# Chapter 1 — Basics

The core MCP building blocks, each written three times: **FastMCP**,
**MCPServer** (official high-level) and the **low-level Server**. Every lesson
folder is a runnable `server.py` + `client.py` pair — except 1.1, which has one
client per transport (`client_stdio.py`, `client_http.py`).

| Lesson | Topic |
|---|---|
| [1.0](./0_three_server_apis/) | Three server APIs, one hello-world |
| [1.1](./1_transports/) | Transports — stdio, Streamable HTTP, mounting into Starlette |
| [1.2](./2_server/) | The server object, metadata |
| [1.3](./3_tools/) | Tools |
| [1.4](./4_resources/) | Resources & templates |
| [1.5](./5_prompts/) | Prompts |
| [1.6](./6_context/) | Context — logging, progress, resources |

Run any lesson:

```bash
cd 3_tools/1_fastmcp && uv sync && uv run python client.py
```

Each lesson has a `COMPARISON.md` with the side-by-side difference and a line
count. The three biggest divergences you will meet:

1. **Context** (1.6) — FastMCP uses a `CurrentContext()` dependency, MCPServer a
   plain type hint, low-level has no Context at all.
2. **`ctx.sample()` is gone** from both high-level APIs. A stateless server
   cannot push a request to a live client.
3. **Logging is deprecated** (SEP-2577). `ctx.info()` still works and emits an
   `MCPDeprecationWarning`; write to `stderr` instead.
