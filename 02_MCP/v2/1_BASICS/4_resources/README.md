# 1.4 — Resources

Resources are passive data the client **reads** by URI. Static
(`library://config`) or templated (`library://books/{book_id}`).

📖 https://gofastmcp.com/servers/resources
📖 https://modelcontextprotocol.io/specification/2026-07-28/server/resources

## Run

```bash
cd 2_mcpserver && uv sync && uv run python client.py
```

```
static resources:
  library://config  (application/json)
templates:
  library://books/{book_id}

ttl_ms: 0 | cache_scope: private
config -> {"name": "City Library", "open": "09:00-18:00"}
book b3 -> {"id": "b3", "title": "Snow Crash", ...}
```

## Notice

- **Tools vs resources:** the model chooses tools; the client reads resources.
  If it has side effects, it is a tool.
- **`ttl_ms` / `cache_scope` are new in 2026-07-28** and appear on every
  list/read result. Default `ttl_ms=0` means "always stale". Chapter 6.5.
- Templates and static resources are listed by **two different RPCs**:
  `resources/list` and `resources/templates/list`.

See [`COMPARISON.md`](./COMPARISON.md).
