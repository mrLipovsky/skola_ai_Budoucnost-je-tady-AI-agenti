# 1.6 — Context

Context is how a tool reaches back into the session: logging, progress,
reading resources, per-request state. **This is the biggest API divergence in
chapter 1.**

📖 https://gofastmcp.com/servers/context

## Run

```bash
cd 1_fastmcp && uv sync && uv run python client.py
```

```
calling index_catalogue:
  [log/info] {'msg': 'indexing 3 books', 'extra': None}
  [progress] 1.0/3.0
  [progress] 2.0/3.0
  [progress] 3.0/3.0
result -> indexed 3 books for City Library
```

## Three things that changed in 2026-07-28

### 1. `ctx.sample()` is GONE

Both high-level APIs removed it. A stateless server cannot push a
`sampling/createMessage` request to a live client. Replacements:

- call an LLM provider API **directly from your server**, or
- use **MRTR** to ask the client for input across a retry (chapter 6.3).

### 2. Logging is deprecated (SEP-2577)

`ctx.info()` still works but emits `MCPDeprecationWarning`. Run
`2_mcpserver` and you will see it — that is intentional:

```
MCPDeprecationWarning: The logging capability is deprecated as of 2026-07-28 (SEP-2577).
```

Recommended replacement for stdio servers: **write to `stderr`**. Never
`print()` to stdout from a stdio server — stdout is the JSON-RPC channel.

### 3. Log delivery is opt-in per request

A 2026-07-28 server emits `notifications/message` **only** for requests carrying
`io.modelcontextprotocol/logLevel` in `_meta`. A `logging_callback` alone
receives nothing — you must also set `log_level=`:

```python
Client(transport, logging_callback=cb, log_level="info")   # <- required
```

See [`COMPARISON.md`](./COMPARISON.md).
