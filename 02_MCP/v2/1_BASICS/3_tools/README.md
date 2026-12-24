# 1.3 — Tools

Tools are the functions the **model** calls. This lesson builds a two-tool book
catalogue and shows how each API turns Python into a JSON Schema.

📖 https://gofastmcp.com/servers/tools
📖 https://modelcontextprotocol.io/specification/2026-07-28/server/tools

## Run

```bash
cd 1_fastmcp && uv sync && uv run python client.py
```

```
- search_books: Search the catalogue by title or author. (readOnly=True)
- get_book: Fetch one book by id. Raises if the id is unknown. (readOnly=True)

search 'gibson' -> [Book(id='b2', title='Neuromancer', ...)]
get_book b1 -> Book(id='b1', title='Dune', ...)
get_book nope -> is_error: True | no such book: nope
```

## Notice

- **Tool errors are results, not exceptions.** A failed tool returns
  `isError=True` with content — the JSON-RPC call itself succeeded. Clients must
  check `result.is_error`.
- `@mcp.tool` (FastMCP, no parens) vs `@server.tool()` (MCPServer, with parens).
- ⚠️ **mcp 2.0.0 renamed camelCase fields to snake_case**:
  `annotations.readOnlyHint` → `annotations.read_only_hint`. The old name still
  works but warns.
- The low-level server needs an explicit `outputSchema` for structured output —
  without one, clients get text only and `fastmcp.Client.data` is `None`.

See [`COMPARISON.md`](./COMPARISON.md).
