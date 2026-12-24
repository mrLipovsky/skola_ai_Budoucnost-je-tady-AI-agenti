# Chapter 0 — What changed, and why

No code. Read this first; everything else in the lesson assumes it.

📖 https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro
📖 https://modelcontextprotocol.io/specification/2026-07-28/changelog

---

## The one-sentence version

MCP stopped being a stateful, bidirectional session protocol and became a
**stateless request/response protocol** — like the rest of the web.

---

## Before and after

**Before (2025-11-25 and earlier)**

```
Client                                  Server
  │──── initialize ──────────────────────▶│   handshake
  │◀─── capabilities ─────────────────────│
  │──── notifications/initialized ───────▶│
  │                                       │
  │   Mcp-Session-Id: abc123  ············│   session established
  │                                       │
  │──── tools/list ──────────────────────▶│
  │──── tools/call ──────────────────────▶│
  │◀─── sampling/createMessage ───────────│   ⚠️ server asks client
  │──── result ──────────────────────────▶│
```

**After (2026-07-28)**

```
Client                                  Server
  │──── server/discover ─────────────────▶│   optional, no state
  │◀─── versions + capabilities ──────────│
  │                                       │
  │──── tools/call ──────────────────────▶│   _meta carries protocolVersion,
  │◀─── result (resultType: complete) ────│   clientCapabilities, clientInfo
  │                                       │
  │──── tools/call ──────────────────────▶│   every request stands alone
  │◀─── resultType: input_required ───────│   ⚠️ MRTR: server *returns* a
  │──── retry + inputResponses ──────────▶│      request instead of pushing one
  │◀─── resultType: complete ─────────────│
```

---

## What was removed

| Gone | Replacement |
|---|---|
| `initialize` + `notifications/initialized` | `_meta` on every request; `server/discover` |
| `Mcp-Session-Id` header, protocol sessions | **server-minted handles as tool arguments** |
| Server-initiated requests (sampling, elicitation, roots) | **MRTR** — `InputRequiredResult` + retry |
| HTTP GET endpoint, `resources/subscribe` | `subscriptions/listen` |
| `ping`, `logging/setLevel`, `notifications/roots/list_changed` | per-request `_meta` log level |
| SSE resumability (`Last-Event-ID`) | re-issue the request |
| `tasks` in core | `io.modelcontextprotocol/tasks` extension |

## What was deprecated

Still functional, 12-month removal window, **do not adopt in new code**:

- **Roots** → pass paths as tool params or resource URIs
- **Sampling** → call an LLM provider API directly from your server
- **Logging** → log to `stderr` (stdio) or use OpenTelemetry
- **HTTP+SSE transport** → Streamable HTTP
- **OAuth Dynamic Client Registration** → Client ID Metadata Documents

## What was added

- **`resultType`** on every result: `"complete"` or `"input_required"`
- **`ttlMs` + `cacheScope`** on all list/read results (`CacheableResult`)
- **`Mcp-Method` / `Mcp-Name`** required headers; `x-mcp-header` passthrough
- **`extensions`** field on client and server capabilities
- OpenTelemetry trace context (`traceparent`, `tracestate`, `baggage`) in `_meta`
- Deterministic `tools/list` ordering, for prompt-cache hits

---

## Why any of this matters

**Statelessness is a deployment story.** A server that needed sticky sessions, a
shared session store, and gateway inspection now runs behind a plain
round-robin load balancer. Any replica can serve any request.

**"Stateless protocol" ≠ "stateless application."** Your app keeps all the state
it wants — it just becomes *explicit*. A tool mints a handle, the model passes
it back:

```
create_basket()                    -> basket_id: "bsk_a1b2c3"
add_item(basket_id="bsk_a1b2c3", sku="shoes")
```

That is the whole trick, and [chapter 7](../7_STATEFUL_BROWSER/) spends itself
on the hardest instance of it: keeping a **browser** open across tool calls.

**The model gains power.** Handles are visible to it, so it can compose them,
reason about them, run two baskets — or two browsers — at once, and hand them
between steps. Hidden session state never allowed that.

---

## What this breaks in Version_2

If you took `Version_2/2_MCP`, the following no longer holds:

1. `from mcp.server.fastmcp import FastMCP` — **module deleted**. Now
   `from mcp.server import MCPServer`.
2. `@server.list_tools()` low-level decorators — **gone**, replaced by
   constructor `on_*` handlers.
3. `ctx.sample()` — **gone from both high-level APIs**. A stateless server
   cannot push a request to a live client.
4. The `2_SSE-OBSOLETE` folder was already named for its fate; SSE is now
   formally deprecated.
5. `fastmcp` 3.x speaks the *old* protocol. You need 4.x.

[Chapter 8](../8_MIGRATION/) is the full migration guide.

---

**Next:** [Chapter 1 — Basics](../1_BASICS/)
