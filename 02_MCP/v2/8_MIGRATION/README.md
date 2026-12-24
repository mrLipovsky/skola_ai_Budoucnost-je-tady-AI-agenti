# Chapter 8 — Migration & deprecations

How to move a `Version_2`-era server to 2026-07-28. Every item below is
something that actually broke while building this lesson, not a theoretical
concern.

📖 https://modelcontextprotocol.io/specification/2026-07-28/deprecated
📖 https://modelcontextprotocol.io/specification/2026-07-28/changelog

---

## 1. Things that stop your code importing or running

### `mcp.server.fastmcp` was deleted

```python
from mcp.server.fastmcp import FastMCP   # ✗ ModuleNotFoundError on mcp 2.0.0
from mcp.server import MCPServer         # ✓
```

The module was renamed `mcp.server.mcpserver` and the class `FastMCP` →
`MCPServer`. The decorators are unchanged. This breaks the **first line** of
almost every `Version_2/2_MCP` example.

### `fastmcp` 3.x cannot speak the new protocol

`fastmcp` 3.x (last: 3.4.7) pins `mcp>=1.24.0,<2.0`. It
is a pre-2026 protocol implementation, and it will not even install beside
`mcp` 2.0.0:

```
× No solution found when resolving dependencies:
╰─▶ ... fastmcp==3.4.7 depends on mcp>=1.24.0,<2.0
    And because your project depends on fastmcp==3.4.7 and mcp==2.0.0,
    we can conclude that your project's requirements are unsatisfiable.
```

Use `fastmcp==4.1.0` (4.x is stable since 2026-08-31, no prerelease flag needed).

### Low-level decorators are gone

```python
@server.list_tools()                     # ✗ no longer exists
async def list_tools(): ...

Server("name", on_list_tools=my_handler) # ✓ constructor arguments
server.add_request_handler(...)          # ✓ or register dynamically
```

### camelCase → snake_case on model attributes

```python
tool.annotations.readOnlyHint   # ⚠ works, but warns
tool.annotations.read_only_hint # ✓
tool.inputSchema                # ⚠ warns
tool.input_schema               # ✓
```

Construction still accepts the wire names (`ToolAnnotations(readOnlyHint=True)`);
only attribute *access* moved.

---

## 2. Deprecated features (12-month window, do not adopt)

| Feature | Status | Migrate to |
|---|---|---|
| **Sampling** | deprecated | call an LLM provider API directly from your server, or use MRTR |
| **Roots** | deprecated | pass paths as tool params, resource URIs, or config |
| **Logging** | deprecated | `stderr` (stdio) or OpenTelemetry |
| **HTTP+SSE transport** | deprecated | Streamable HTTP |
| **OAuth Dynamic Client Registration** | deprecated | Client ID Metadata Documents |
| `includeContext: "thisServer"/"allServers"` | deprecated | omit, or `"none"` |

`ctx.info()` still works and emits:

```
MCPDeprecationWarning: The logging capability is deprecated as of 2026-07-28 (SEP-2577).
```

Lesson [1.6](../1_BASICS/6_context/) keeps one on purpose so you see it.

---

## 3. Things that changed shape silently

These are the dangerous ones — no exception, just wrong behaviour.

### `ctx.sample()` no longer exists

Removed from **both** high-level APIs. A stateless server cannot push a request
to a live client.

### `ctx.elicit()` fails on stateless transports

It still exists, and still uses the old back-channel:

```
MCPError: Cannot send 'elicitation/create': this transport context has no
          back-channel for server-initiated requests.
```

Return an `InputRequiredResult` instead — see [6.3 MRTR](../6_MCP_V2_PROTOCOL/3_mrtr/).

### Log delivery is opt-in per request

A `logging_callback` **alone receives nothing**. The server only emits
`notifications/message` for requests carrying
`io.modelcontextprotocol/logLevel` in `_meta`:

```python
Client(transport, logging_callback=cb, log_level="info")   # <- the opt-in
```

### `params.meta` is a TypedDict

```python
token = getattr(params.meta, "progress_token", None)  # ✗ always None
token = params.meta.get("progress_token")             # ✓
```

Get this wrong and progress notifications silently never fire.

### A bare `-> dict` produces no output schema

```python
@server.tool()
def create_basket() -> dict:          # ✗ structured_content is None
def create_basket() -> BasketHandle:  # ✓ Pydantic model
```

### `result.data` is not portable

`fastmcp.Client.data` is derived from the server's **output schema**. Against a
server that publishes none, it is `None` even though the call succeeded. Read
`result.content` when you do not control the server.

---

## 4. Protocol-level changes

| Was | Now |
|---|---|
| `initialize` + `notifications/initialized` | `_meta` on every request; `server/discover` |
| `Mcp-Session-Id` | **server-minted handles as tool arguments** |
| `resources/subscribe` + HTTP GET | `subscriptions/listen` |
| `ping`, `logging/setLevel`, `notifications/roots/list_changed` | removed |
| SSE resumability (`Last-Event-ID`) | removed — re-issue the request |
| tasks in core | `io.modelcontextprotocol/tasks` extension |
| resource-not-found `-32002` | `-32602` (Invalid Params) |
| — | `resultType` required on every result |
| — | `ttlMs` + `cacheScope` on cacheable results |
| — | `Mcp-Method` / `Mcp-Name` request headers |

New error-code policy: `-32000..-32019` implementation-defined (existing SDK
usage grandfathered), `-32020..-32099` reserved for the spec. The codes added
in draft were renumbered accordingly — `HeaderMismatch` `-32001`→`-32020`,
`MissingRequiredClientCapability` `-32003`→`-32021`,
`UnsupportedProtocolVersion` `-32004`→`-32022`.

---

## 5. Migrating a stateful server

The big one, and the reason [chapter 7](../7_STATEFUL_BROWSER/) exists.

**Before:** a browser/connection/cursor tied to the session, cleaned up on
disconnect.

**After:** mint an opaque handle, return it, let the model pass it back.

```python
launch_browser()               -> {"browser_id": "brw_a1b2c3"}
navigate(browser_id, url)
close_browser(browser_id)
```

Checklist:

- [ ] opaque handles, ≥128 bits of entropy
- [ ] validate `(handle, auth_context)` on **every** call
- [ ] TTL expiry, documented in the tool description
- [ ] legible expiry errors so the model can recover unaided
- [ ] an explicit `close_*()` / `destroy_*()` tool
- [ ] registry moved out of process memory if you run more than one replica

---

## 6. Serving both eras

FastMCP 4 serves handshake-era **and** stateless clients from one deployment,
and the official client negotiates automatically:

```python
Client(transport, mode="auto")   # default: probe server/discover,
                                 # fall back to initialize for old servers
Client(transport, mode="legacy") # force the old handshake
```

So you can migrate the server first and let old clients keep working.

---

## 7. Order of work

1. Bump to `mcp==2.0.0` / `fastmcp==4.1.0`; fix the imports (§1).
2. Fix snake_case attribute access; run with warnings visible.
3. Replace `ctx.sample()` with a direct LLM call.
4. Replace `ctx.elicit()` with MRTR.
5. Move logging to `stderr`.
6. Replace session state with handles (§5).
7. Move off HTTP+SSE to Streamable HTTP.
8. Add `ttlMs`/`cacheScope` hints and make `tools/list` ordering deterministic.
