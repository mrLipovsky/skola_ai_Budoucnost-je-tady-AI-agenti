# 3 — MCP tools

Deep agents consume MCP tools through `langchain.mcp` (`MCPAdapter`) — the
same pattern as `1_langchain/12_agent_mcp`, but fully local:

- `server.py` is a minimal **FastMCP** server with two currency tools,
  running over **stdio** (the agent process spawns it as a subprocess —
  no network, no API keys).
- `MCPAdapter({"mcpServers": {...}})` starts the server, and
  `await mcp.list_tools()` converts its MCP tools into LangChain tools, which
  are passed to `create_deep_agent(tools=...)` exactly like custom `@tool`
  functions. The whole run stays inside `async with mcp:`, so every tool call
  reuses one server process.
- `langchain.mcp` is in beta: the import prints a `LangChainBetaWarning`.

MCP tools are **async**, so the agent must be called with
`ainvoke`/`astream`.

## Run

```bash
uv run main.py
```
