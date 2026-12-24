# The three MCP server APIs — master comparison

Everything here was verified against the packages actually installed
(`fastmcp==4.1.0`, `mcp==2.0.0`), not read off a docs page.

---

## Version trap

This is the first thing to get right, and it is not obvious.

| Package | Depends on | Protocol era |
|---|---|---|
| `fastmcp` **4.x** (4.1.0 used here) | `mcp>=2.0.0,<3.0.0` | **2026-07-28** ✅ |
| `fastmcp` 3.x (last: 3.4.7) | `mcp>=1.24.0,<2.0` | pre-2026 handshake ❌ |
| `mcp` **2.0.0** | — | **2026-07-28** ✅ |

The protocol version comes from the `mcp` package in your environment — for
the client *and* the server. `fastmcp` 3.x pins `mcp<2.0`, so it speaks the old
handshake protocol, and it cannot be installed alongside `mcp` 2.0.0 at all:

```
× No solution found when resolving dependencies:
╰─▶ Because fastmcp-slim[client]==3.4.7 depends on mcp>=1.24.0,<2.0
    and fastmcp==3.4.7 depends on fastmcp-slim[client]==3.4.7, we can
    conclude that fastmcp==3.4.7 depends on mcp>=1.24.0,<2.0.
    And because your project depends on fastmcp==3.4.7 and mcp==2.0.0,
    we can conclude that your project's requirements are unsatisfiable.
```

So every project in this lesson pins `fastmcp==4.1.0` (stable since 4.0.0 on
2026-08-31 — no prerelease flag needed). An old lockfile or an old pin like
`fastmcp<4` silently keeps you on MCP v1. Check `client.protocol_version`.

---

## The rename that breaks Version_2

`mcp.server.fastmcp` **no longer exists** in `mcp` 2.0.0:

| Version_2 (`mcp` 1.x) | Version_3 (`mcp` 2.0.0) |
|---|---|
| `from mcp.server.fastmcp import FastMCP` | `from mcp.server import MCPServer` |
| `mcp.server.fastmcp` module | `mcp.server.mcpserver` module |
| `FastMCP` class | `MCPServer` class |

The ergonomics survived (`@server.tool()`, `@server.resource()`, `server.run()`).
The name did not. Note this class is **unrelated** to Prefect's `fastmcp`
package, despite the shared history.

The low-level server was rewritten too:

| Version_2 | Version_3 |
|---|---|
| `@server.list_tools()` decorator | `Server(..., on_list_tools=fn)` ctor arg |
| `@server.call_tool()` decorator | `Server(..., on_call_tool=fn)` ctor arg |
| — | `add_request_handler()` / `add_notification_handler()` |

---

## Feature matrix

| Capability | FastMCP | MCPServer | low-level Server |
|---|---|---|---|
| **Tools** | `@mcp.tool` | `@server.tool()` | `on_list_tools` + `on_call_tool` |
| **Resources** | `@mcp.resource(uri)` | `@server.resource(uri)` | `on_list_resources` + `on_read_resource` |
| **Resource templates** | ✅ `{param}` | ✅ `{param}` | `on_list_resource_templates` |
| **Prompts** | `@mcp.prompt` | `@server.prompt()` | `on_list_prompts` + `on_get_prompt` |
| **Context** | `CurrentContext()` dep | `ctx: Context` hint | `ServerRequestContext` arg |
| **Progress** | `ctx.report_progress()` | `ctx.report_progress()` | manual notification |
| **Elicitation** | `ctx.elicit()` | `ctx.elicit()` / `elicit_url()` | manual |
| **Structured output** | auto from type hints | `structured_output=` | hand-built schema |
| **Authentication** | many providers (GitHub, Google, Azure, JWT, WorkOS…) | `auth=AuthSettings`, `token_verifier` | ASGI middleware |
| **Authorization** | **per-component** `auth=require_scopes(...)` | **server-wide only** `RequireAuthMiddleware` | manual |
| **Role-based auth** | ✅ `require_roles()` | ❌ | ❌ |
| **Tool Search** | ✅ Regex / BM25 | ❌ | ❌ |
| **Resources/Prompts as tools** | ✅ | ❌ | ❌ |
| **Skills** | ✅ `SkillsDirectoryProvider` | ❌ | ❌ |
| **Component versioning** | ✅ `version=` + `VersionFilter` | ❌ | ❌ |
| **Caching (`ttlMs`)** | `cache_ttl` | `CacheHint(ttl_ms=, scope=)` | set on result |
| **Subscriptions** | built-in | `SubscriptionBus` | `on_subscriptions_listen` |
| **Tasks** | `tasks=` param | `Extension` + `MethodBinding` | manual |
| **Client** | `fastmcp.Client` | `mcp.client.Client` | `ClientSession` |
| **Client MRTR** | built-in | auto round-trips | manual retry loop |
| **Multi-server client** | multi-server config | `session_group` | manual |

The ❌ rows are not oversights — there is no skills, transforms, BM25 or
component-versioning code anywhere in `mcp` 2.0.0. Chapters 2–4 hand-roll the
equivalents so you can see the cost.

---

## Verified interoperability

Any client speaks to any server. Run over **real stdio subprocesses**, not
in-process shortcuts:

| Client ↓ / Server → | FastMCP | MCPServer |
|---|---|---|
| **official `Client`** | ✅ `5` (proto 2026-07-28) | ✅ `5` (proto 2026-07-28) |
| **`fastmcp.Client`** | ✅ `5` | ✅ `addOutput(result=5)` |

One difference worth noting: `fastmcp.Client` unwraps structured output into
`result.data`, while the official `Client` hands you `result.content` (text
blocks) plus `result.structured_content` (the raw dict). Same bytes on the wire;
different ergonomics.

---

## Which should you use?

| If you need… | Use |
|---|---|
| Per-tool authorization scopes | **FastMCP** — the others have no per-tool auth |
| Tool search / skills / component versioning | **FastMCP** — only implementation |
| Batteries-included OAuth (GitHub, Google, Azure…) | **FastMCP** |
| Minimum dependency footprint | **MCPServer** — 31 packages, not 72 |
| Custom transport, routing, or exact wire control | **low-level `Server`** |
| To build your own framework | **low-level `Server`** |

Default recommendation for new work: **FastMCP** if you want features,
**MCPServer** if you want a stable release. Low-level only when you have a
specific reason — it is roughly 3–5× the code for the same behaviour, as each
chapter's line counts show.
