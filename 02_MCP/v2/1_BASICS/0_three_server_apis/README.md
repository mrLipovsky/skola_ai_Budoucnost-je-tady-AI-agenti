# 1.0 — Three server APIs, one hello-world

The same server — a single `add` tool — written three ways, each with its own
matching client. This is the orientation lesson; everything later assumes you
know which API you are looking at.

Successor to `Version_2/2_MCP/1_STDIO/0_simplest_stdio/{0_FastMCP,1_LowLevel}`.

📖 https://modelcontextprotocol.io/docs/2026-07-28/develop/build-server

## Run it

```bash
cd 1_fastmcp    && uv sync && uv run python client.py
cd 2_mcpserver  && uv sync && uv run python client.py
cd 3_lowlevel   && uv sync && uv run python client.py
```

Expected output (all three compute `5`):

```
# 1_fastmcp
tools: ['add']
add(2, 3) = 5

# 2_mcpserver
protocol: 2026-07-28
tools: ['add']
add(2, 3) = 5
structured: {'result': 5}

# 3_lowlevel
protocol: 2026-07-28
server: hello-lowlevel
tools: ['add']
add(2, 3) = 5
```

## The naming trap

Two of these three are called some variant of *FastMCP*:

| You write | You get | Package |
|---|---|---|
| `from fastmcp import FastMCP` | Prefect's FastMCP | `fastmcp==4.1.0` |
| `from mcp.server import MCPServer` | official high-level | `mcp==2.0.0` |
| `from mcp.server import Server` | official low-level | `mcp==2.0.0` |

**`from mcp.server.fastmcp import FastMCP` — the Version_2 import — no longer
exists.** That module was removed in `mcp` 2.0.0 and renamed `mcp.server.mcpserver`.

See [`COMPARISON.md`](./COMPARISON.md) for the line-by-line difference.

**Next:** [1.1 Transports](../1_transports/)
