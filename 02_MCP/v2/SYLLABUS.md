# Lesson 2 — MCP (Model Context Protocol)

**Version_3 / 2_MCP** — proposed syllabus

This lesson is a full rewrite of `Version_2/2_MCP`, not an update. The reason is
part B: the **2026-07-28** protocol revision turns MCP from a *stateful,
bidirectional session protocol* into a *stateless request/response protocol*.
The handshake is gone, sessions are gone, and Sampling / Roots / Logging are
deprecated. Most of what `Version_2/2_MCP` teaches is now the "old era".

FastMCP 4 is the practical consequence of that shift — features like Tool
Search, transforms, versioning and background tasks exist largely to give back
capabilities the stateless core took away. So the two halves of this lesson are
not independent topics; **B explains why A looks the way it does.**

Every concept is taught **three times — once per API**, each as a working
**server + client pair**, with a `COMPARISON.md` in each lesson folder. See
"Teaching format" below.

The lesson ends on **chapter 7**, a Playwright/browser case study: the browser
is the sharpest possible demonstration of statelessness, since keeping one open
across tool calls is exactly what people used sessions for. SEP-2567 names
`browser_id` as a canonical example of its replacement.

---

## The three server APIs

There are now **three** ways to write an MCP server in Python, and two of them
are called some variant of *FastMCP*. This is addressed head-on in chapter 1.0.

| # | API | Package | Import |
|---|---|---|---|
| 1 | **FastMCP** (Prefect) | `fastmcp` 4.1.0 | `from fastmcp import FastMCP` |
| 2 | **MCPServer** (official) | `mcp` 2.0.0 | `from mcp.server import MCPServer` |
| 3 | **low-level Server** (official) | `mcp` 2.0.0 | `from mcp.server import Server` |

**Breaking change that kills the Version_2 code:** `mcp.server.fastmcp` no
longer exists in `mcp` 2.0.0. The module was renamed to `mcp.server.mcpserver`
and the class `FastMCP` → `MCPServer`. So every V2 example starting with
`from mcp.server.fastmcp import FastMCP` fails on the current SDK.

**The low-level server was rewritten too.** The old decorator style
(`@server.list_tools()`) is gone; registration is now constructor-based
(`Server("name", on_list_tools=..., on_call_tool=...)`) plus
`add_request_handler()` / `add_notification_handler()`.

## The three client APIs

Clients mirror the servers in three tiers — so "server AND client in every
lesson" lines up naturally with the three-way split.

| # | API | Package | Import |
|---|---|---|---|
| 1 | **FastMCP Client** | `fastmcp` | `from fastmcp import Client` |
| 2 | **Client** (official, new in 2.0.0) | `mcp` | `from mcp.client import Client` |
| 3 | **ClientSession** (official, low-level) | `mcp` | `from mcp.client.session import ClientSession` |

Notable client-side additions in `mcp` 2.0.0, all worth a lesson:

- `mcp/client/_input_required.py` — **automatic MRTR round-trip handling**, with
  `InputRequiredRoundsExceededError` as the runaway guard. This is the client
  half of chapter 6.3.
- `mcp/client/session_group.py` — talk to several servers at once.
- `mcp/client/subscriptions.py` + `ListenRoute` — the `subscriptions/listen`
  client.
- `mcp/client/caching.py` — honouring `ttlMs` / `cacheScope`.
- `Client.protocol_version`, `.server_info`, `.server_capabilities` — the
  `server/discover` surface.

---

## Master feature matrix

Verified against the shipped `mcp` 2.0.0 wheel and the FastMCP docs. This table
is itself a deliverable — it becomes `Version_3/2_MCP/COMPARISON.md`.

| Capability | FastMCP (Prefect) | MCPServer (official) | low-level Server |
|---|---|---|---|
| **Tools** | `@mcp.tool` | `@server.tool()` | `on_list_tools` + `on_call_tool` |
| **Resources** | `@mcp.resource(uri)` | `@server.resource(uri)` | `on_list_resources` + `on_read_resource` |
| **Resource templates** | ✅ `{param}` | ✅ `{param}` | `on_list_resource_templates` |
| **Prompts** | `@mcp.prompt` | `@server.prompt()` | `on_list_prompts` + `on_get_prompt` |
| **Context injection** | `CurrentContext()` dep | `ctx: Context` type hint | `ServerRequestContext` arg |
| **Progress** | `ctx.report_progress()` | `ctx.report_progress()` | manual notification |
| **Elicitation** | `ctx.elicit()` | `ctx.elicit()` / `elicit_url()` | manual |
| **Structured output** | auto from type hints | `structured_output=` | hand-built schema |
| **Authentication** | many providers (GitHub, Google, Azure, JWT, WorkOS…) | `auth=AuthSettings`, `token_verifier` | ASGI middleware, manual |
| **Authorization** | **per-component** `auth=require_scopes(...)` | **server-wide only** `RequireAuthMiddleware(required_scopes=[…])` | manual |
| **Role-based auth** | ✅ `require_roles()` *(4.0)* | ❌ | ❌ |
| **Tool Search** | ✅ Regex / BM25 *(3.1)* | ❌ | ❌ |
| **Resources/Prompts as tools** | ✅ *(3.0)* | ❌ | ❌ |
| **Skills** | ✅ `SkillsDirectoryProvider` *(3.0)* | ❌ | ❌ |
| **Component versioning** | ✅ `version=` + `VersionFilter` *(3.0)* | ❌ | ❌ |
| **Caching (`ttlMs`)** | `cache_ttl` *(4.0)* | `CacheHint(ttl_ms=, scope=)`, `cache_hints=` | set `ttl_ms` on result |
| **Subscriptions** | built-in | `SubscriptionBus`, `InMemorySubscriptionBus` | `on_subscriptions_listen` |
| **Tasks** | `tasks=` param | `Extension` + `MethodBinding("tasks/get")` | manual |
| **MRTR support** | guard pattern | `ctx.input_responses`, `ctx.request_state` | raw `InputRequiredResult` |
| **Client** | `fastmcp.Client` | `mcp.client.Client` | `ClientSession` |
| **Client MRTR** | built-in | auto round-trips (`_input_required`) | manual retry loop |
| **Multi-server client** | multi-server config | `session_group` | manual |

⚠️ **Honest caveat on your request:** chapters 3, 4 and 5 (Tool Search,
transforms, Skills, component versioning) have **no counterpart** in the
official SDK — I verified there is no skills, transforms, BM25 or component-
versioning code anywhere in `mcp` 2.0.0. Teaching them "three ways" is
impossible. What I propose instead for those chapters is more useful than a
fake parallel: **implement the equivalent by hand** in `2_mcpserver/` and
`3_lowlevel/`, and let the line count make the argument. Tool Search by hand is
~40 lines; Skills by hand is ~60. That turns "FastMCP has more features" from a
claim into something the student measures.

---

## Teaching format

**Every lesson ships a server *and* a client, in all three tiers.** Each of the
three folders is a self-contained pair — you can run that folder alone and see
the full round trip, without reaching into a sibling.

```
<lesson>/
├── 1_fastmcp/
│   ├── my_server/        from fastmcp import FastMCP
│   ├── my_client/        from fastmcp import Client
│   └── README.md
├── 2_mcpserver/
│   ├── my_server/        from mcp.server import MCPServer
│   ├── my_client/        from mcp.client import Client
│   └── README.md
├── 3_lowlevel/
│   ├── my_server/        from mcp.server import Server
│   ├── my_client/        from mcp.client.session import ClientSession
│   └── README.md
└── COMPARISON.md
```

Pairing each server with its *own tier's* client is deliberate: it shows the
client-side divergence too (e.g. FastMCP's `Client` vs the official `Client`'s
automatic MRTR round-trips vs hand-writing the retry loop on `ClientSession`).
Each lesson also notes that **any client talks to any server** — that's the
whole point of a protocol — and the `COMPARISON.md` includes one cross-check
run proving it.

`COMPARISON.md` is the payload of each lesson and always answers the same four
questions:

1. **Same code** — what is identical across all three?
2. **What's different** — the actual API divergence, with both snippets inline.
3. **What it costs** — lines of code for the same behaviour, server *and* client.
4. **Which to pick** — the recommendation for this specific feature.

Where an API genuinely cannot do something, that folder holds a
`NOT_SUPPORTED.md` explaining *why*, plus the hand-rolled equivalent.

---

## Version situation (read before writing any code)

> **Corrected during implementation.** An earlier draft of this syllabus said
> chapters 1–5 could run on stable `fastmcp` 3.4.7. **That is wrong**, and the
> reason matters enough to teach:

| Package | Version used | Depends on | Protocol era |
|---|---|---|---|
| `fastmcp` | **4.1.0** (stable) | `mcp>=2.0.0,<3.0.0` | **2026-07-28** ✅ |
| ~~`fastmcp`~~ | ~~3.x (last: 3.4.7)~~ | `mcp>=1.24.0,<2.0` | pre-2026 handshake ❌ |
| `mcp` (official SDK) | **2.0.0** | — | **2026-07-28** ✅ |

`fastmcp` 3.x pins `mcp<2.0`, so it **cannot speak the 2026-07-28 protocol
and cannot even be installed alongside `mcp` 2.0.0** — the resolver rejects it
outright. Since this whole lesson is about MCP v2, **every project uses
`fastmcp==4.1.0`**, not just the three v4-specific features.

> **Updated 2026-10-09.** The lesson was first built on `fastmcp==4.0.0b2` with
> `[tool.uv] prerelease = "allow"`. `fastmcp` 4.0.0 went stable on 2026-08-31,
> so the pin is now `4.1.0` and the prerelease flag is gone.

Each project therefore carries:

```toml
requires-python = ">=3.12,<3.14"
dependencies = ["fastmcp==4.1.0"]   # or "mcp==2.0.0"
```

**Verified working** before any lesson was written: all three servers and all
three clients, in-process *and* over real stdio, all reporting protocol
`2026-07-28`, in all 4 cross-tier combinations (see `COMPARISON.md`).

---

## Proposed structure

```
Version_3/2_MCP/
├── README.md                      ← lesson index
├── COMPARISON.md                  ← the master matrix above
├── 0_WHATS_NEW/                   ← primer (no code)
├── 1_BASICS/
│   ├── 0_three_server_apis/
│   ├── 1_transports/
│   ├── 2_server/
│   ├── 3_tools/
│   ├── 4_resources/
│   ├── 5_prompts/
│   └── 6_context/
├── 2_TRANSFORMS/
│   ├── 1_tool_search/
│   ├── 2_resources_as_tools/
│   └── 3_prompts_as_tools/
├── 3_SKILLS/
├── 4_VERSIONING/
├── 5_AUTH/
│   ├── 1_authentication/
│   └── 2_authorization/
├── 6_MCP_V2_PROTOCOL/
│   ├── 1_stateless_core/
│   ├── 2_discovery/
│   ├── 3_mrtr/
│   ├── 4_subscriptions/
│   ├── 5_caching/
│   └── 6_tasks/
├── 7_STATEFUL_BROWSER/            ← Playwright case study ⭐
│   ├── 0_the_problem/
│   ├── 1_handle_pattern/
│   ├── 2_browser_server/
│   ├── 3_real_playwright_mcp/
│   └── 4_scaling/
└── 8_MIGRATION/
```

---

# Chapter 0 — What changed, and why (primer)

No code. ~10 minutes. The "MCP you may already know" vs the MCP of 2026-07-28.
One diagram: old handshake+session flow beside the new stateless flow.

Covers: death of `initialize`, death of `Mcp-Session-Id`, `server/discover`,
MRTR replacing server-initiated requests, what got deprecated (Roots, Sampling,
Logging, HTTP+SSE, DCR).

📖 https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro
📖 https://modelcontextprotocol.io/specification/2026-07-28/changelog
📖 https://blog.modelcontextprotocol.io/posts/2026-07-28/

---

# Part A — The three APIs, feature by feature

## Chapter 1 — Basics

### 1.0 Three server APIs, one hello-world

Orientation, and successor to
`Version_2/2_MCP/1_STDIO/0_simplest_stdio/{0_FastMCP,1_LowLevel}`. The *same*
one-tool server three ways, plus the naming trap (`mcp.server.fastmcp` is gone),
the master matrix, and a decision flowchart.

📖 https://modelcontextprotocol.io/docs/2026-07-28/develop/build-server
📖 https://modelcontextprotocol.io/docs/2026-07-28/sdk

### 1.1 Transports

The same two-tool server over STDIO and Streamable HTTP, in all three APIs,
with one client per transport. All three: `run()` with a transport, an HTTP
client, and mounting into Starlette beside a `/healthz` route. A
`server_pid` tool shows the real difference: over STDIO every client starts its
own server process, over HTTP all clients share one. SSE is deprecated — this
is the direct replacement for `Version_2/2_MCP/2_SSE-OBSOLETE` and the
successor to `Version_2/2_MCP/3_STREAMABLE_HTTP`.

📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http
📖 https://gofastmcp.com/servers/server

### 1.2 The server object

Constructor options across all three. **Different:** FastMCP has
`instructions`/`transforms`/`providers`/`mask_error_details`/`list_page_size`;
MCPServer has `extensions`/`cache_hints`/`subscriptions`/`request_state_security`
/`middleware`; low-level has `create_initialization_options()` +
`get_capabilities()`.

📖 https://gofastmcp.com/servers/server

### 1.3 Tools

**Same:** type hints → JSON Schema, annotations, structured output.
**Different:** FastMCP `@mcp.tool` takes `auth=` and `version=`; MCPServer
`@server.tool()` takes `structured_output=`/`icons=`/`meta=` but **no auth**;
low-level requires you to return `ListToolsResult` and dispatch on name yourself.

📖 https://gofastmcp.com/servers/tools
📖 https://modelcontextprotocol.io/specification/2026-07-28/server/tools

### 1.4 Resources

Static vs templated URIs, MIME types, binary. **Different:** low-level splits
`on_list_resources` / `on_list_resource_templates` / `on_read_resource` into
three handlers that the decorators hide.

📖 https://gofastmcp.com/servers/resources
📖 https://modelcontextprotocol.io/specification/2026-07-28/server/resources

### 1.5 Prompts

`@mcp.prompt` vs `@server.prompt()` vs `on_list_prompts`/`on_get_prompt`.

📖 https://gofastmcp.com/servers/prompts
📖 https://modelcontextprotocol.io/specification/2026-07-28/server/prompts

### 1.6 Context

The biggest API divergence in Part A.

- **FastMCP:** `CurrentContext()` dependency *(v2.14+)*; legacy bare
  `ctx: Context` hint; `get_context()`.
- **MCPServer:** `ctx: Context` type hint only. Has `elicit_url()`,
  `notify_*_changed()`, `input_responses`, `request_state`,
  `client_capabilities`, `protocol_version` — the MRTR surface.
- **low-level:** no Context at all; handlers receive `ServerRequestContext`.

⚠️ **Teaching point:** `ctx.sample()` and Roots are **gone from both** high-level
APIs. A stateless server cannot push a request to a live client. This is the
single biggest break from `Version_2`. Show the replacements: call an LLM
directly from the server, or use MRTR (6.3).

📖 https://gofastmcp.com/servers/context

## Chapter 2 — Transforms *(FastMCP-only)*

Framing: *"the server decides how its capabilities are presented."* Each lesson
ships the FastMCP one-liner plus a hand-rolled equivalent for the other two.

### 2.1 Tool Search *(FastMCP 3.1.0+)*

`RegexSearchTransform` vs `BM25SearchTransform`, synthetic `search_tools` /
`call_tool`, `max_results`, `always_visible`.
**Others:** hand-roll the two synthetic tools (~40 lines). Demo with ~60
generated tools, comparing `tools/list` token cost with and without.

📖 https://gofastmcp.com/servers/transforms/tool-search

### 2.2 Resources as tools *(3.0.0+)*

`ResourcesAsTools(mcp)` → `list_resources` + `read_resource`; base64 for binary;
takes a *server*, not a provider.
**Others:** two ordinary tools wrapping the resource manager — this one is
genuinely easy to replicate, and worth showing for exactly that reason.

📖 https://gofastmcp.com/servers/transforms/resources-as-tools

### 2.3 Prompts as tools *(3.0.0+)*

`PromptsAsTools(mcp)` → `list_prompts` + `get_prompt`.

📖 https://gofastmcp.com/servers/transforms/prompts-as-tools

## Chapter 3 — Skills *(FastMCP-only, 3.0.0+)*

`SKILL.md` + frontmatter, `SkillProvider`, `SkillsDirectoryProvider(roots=[…])`
with project-over-user precedence, vendor providers (`ClaudeSkillsProvider`,
`CursorSkillsProvider`, `VSCodeSkillsProvider`). We write one small skill from
scratch rather than only pointing at `~/.claude/skills`.
**Others:** hand-rolled skill loader (~60 lines: walk dir, parse frontmatter,
expose as prompts/resources).

📖 https://gofastmcp.com/servers/providers/skills
📖 https://modelcontextprotocol.io/docs/2026-07-28/develop/build-with-agent-skills

## Chapter 4 — Versioning *(FastMCP-only, 3.0.0+)*

`@mcp.tool(version="1.0")`, the all-or-nothing rule (mixing versioned and
unversioned same-name components raises `ValueError`), `VersionFilter`,
client-side `call_tool(..., version=)` and `_meta.fastmcp.version`, PEP 440 vs
lexicographic ordering, migration workflow.
**Others:** the naive alternative — `calculate_v2` as a separate tool name — and
why that pollutes the catalog.

⚠️ Keep distinct from **protocol** versioning (6.1/6.2). Same word, two
different things; explicit callout box.

📖 https://gofastmcp.com/servers/versioning
📖 https://modelcontextprotocol.io/docs/2026-07-28/learn/versioning

## Chapter 5 — Auth

### 5.1 Authentication

Why MCP auth is unusual (no human in the loop). **FastMCP:** four models —
`JWTVerifier`, `RemoteAuthProvider` (DCR), OAuth Proxy for GitHub/Google/Azure,
full OAuth server, plus `MultiAuth`. **MCPServer:** `auth=AuthSettings`,
`token_verifier=`, `auth_server_provider=` — real but far less batteries-
included. **low-level:** `BearerAuthBackend` + ASGI middleware by hand.

Runnable offline via JWT; GitHub path documented with `.env.example`.

📖 https://gofastmcp.com/servers/auth/authentication

### 5.2 Authorization — **the sharpest difference in the course**

- **FastMCP:** per-component `@mcp.tool(auth=require_scopes("admin"))`, on tools
  *and* resources *and* prompts. Controls **visibility and access** — an
  unauthorized tool vanishes from listings *and* 404s on direct lookup.
  *(4.0)* `require_roles(..., extract=…)`, `InsufficientScopeError`.
- **MCPServer:** **no per-tool authorization exists.** `@server.tool()` has no
  `auth` parameter. Only server-wide
  `RequireAuthMiddleware(required_scopes=[...])` — all-or-nothing for the whole
  server. Per-tool checks must be written inside each tool body.
- **low-level:** entirely manual.

This is the chapter where the matrix earns its keep — if a student needs
per-tool scopes, the API choice is made for them.

📖 https://gofastmcp.com/servers/authorization
📖 https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/authorization
📖 https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices

---

# Part B — MCP 2026-07-28 ("MCP v2")

Protocol level. Here the three-way split inverts: **low-level leads**, because
it's the only place the wire format is visible. Each lesson shows the raw
JSON-RPC (low-level + `curl`), then what each high-level API does for you.
MCP Inspector throughout.

📖 https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector

## Chapter 6 — The protocol

### 6.1 Stateless core

No `initialize`, no `Mcp-Session-Id`. `_meta` carries
`io.modelcontextprotocol/protocolVersion`, `clientCapabilities`, `clientInfo`;
servers answer with `serverInfo`. Required `resultType` (`"complete"` vs
`"input_required"`). State via **server-minted handles passed as ordinary tool
arguments**. Required `Mcp-Method` / `Mcp-Name` headers, `x-mcp-header`, and the
loss of SSE resumability (`Last-Event-ID` gone).

📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/index
📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http
📖 https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture

### 6.2 Discovery

`server/discover` — mandatory, advertises protocol versions, capabilities,
identity. Up-front version selection; backward-compat probe on STDIO. The
`extensions` capability field. Low-level: `get_capabilities()` /
`create_initialization_options()`.

📖 https://modelcontextprotocol.io/specification/2026-07-28/server/discover

### 6.3 MRTR — Multi Round-Trip Requests ⭐

The conceptual heart of the new spec, and the replacement for
`sampling/createMessage`, `elicitation/create` and `roots/list`. Server returns
`InputRequiredResult` with `inputRequests`; client retries carrying
`inputResponses`; `requestState` correlates across retries.

Three ways: FastMCP guard pattern · MCPServer `ctx.elicit()` +
`ctx.input_responses` / `ctx.request_state` · low-level raw
`InputRequiredResult`. Deserves a diagram and a hand-written client loop.

📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/mrtr
📖 https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation

### 6.4 Subscriptions

`subscriptions/listen` replaces the HTTP GET endpoint and
`resources/subscribe`/`unsubscribe`. Opt-in types, `subscriptionId`. Contrast
with request-scoped notifications (progress, message) that still ride the
originating response stream. MCPServer: `SubscriptionBus` /
`InMemorySubscriptionBus` / `ListenHandler`; low-level:
`on_subscriptions_listen`.

📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/subscriptions
📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/progress
📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/cancellation

### 6.5 Caching

`CacheableResult` — required `ttlMs` + `cacheScope`. Deterministic `tools/list`
ordering for prompt-cache hits. MCPServer: `CacheHint(ttl_ms=, scope=)` and the
`cache_hints=` constructor param. FastMCP: `cache_ttl` *(4.0)*.

📖 https://modelcontextprotocol.io/specification/2026-07-28/server/utilities/caching
📖 https://modelcontextprotocol.io/specification/2026-07-28/server/utilities/pagination

### 6.6 Tasks (extension)

Out of core, into `io.modelcontextprotocol/tasks`: polling via `tasks/get`,
`tasks/update` for client→server input, no `tasks/list`, no per-request opt-in.
MCPServer models this with `Extension` + `MethodBinding("tasks/get")` +
`ToolBinding`; FastMCP with the `tasks=` parameter.

📖 https://modelcontextprotocol.io/docs/extensions/overview

---

## Chapter 7 — Stateful apps on a stateless protocol ⭐ (Playwright case study)

The capstone of Part B, and the chapter that makes statelessness concrete
instead of theoretical. It replaces `Version_2/2_MCP/5_SAMPLES/0_Playwright`.

The browser is the *perfect* teaching vehicle here, because the spec authors
used it themselves: SEP-2567 names `browser_id` alongside `basket_id` as the
canonical handle example. A browser is expensive to start, must survive across
many tool calls, and is exactly what people assumed sessions were for.

### 7.0 The problem

Start from the V2 mental model: the browser stayed open because *the connection
stayed open*. Session dies → browser dies.

Then break it. Under 2026-07-28 there is no `Mcp-Session-Id` and no sticky
routing, so:

- Call 1 `navigate()` lands on replica A, call 2 `click()` lands on replica B —
  which has no browser.
- Even single-replica, lifetime was never well-defined. The ecosystem's own
  complaint, verbatim: a Playwright MCP server that tied a browser to "the
  session" might keep it alive for the whole chat (good) *or* throw it away
  after every tool call — nobody could tell which.

Conclusion to land: **the protocol lost its session; the application did not
lose its state.** Those are different layers.

### 7.1 The server-minted handle pattern

The replacement, straight from SEP-2567: a tool mints an opaque handle, the
model passes it back as an ordinary argument.

```
→ tools/call  { "name": "launch_browser", "arguments": {} }
← result      { "structuredContent": { "browser_id": "brw_a1b2c3" } }

→ tools/call  { "name": "navigate",
                "arguments": { "browser_id": "brw_a1b2c3",
                               "url": "https://example.com" } }
```

The discipline the SEP asks for — every point becomes a rule in the lesson:

- **Opaque handles.** `brw_a1b2c3`, never `browser_user42_2026-03-11`.
- **Validate `(handle, auth_context)` on every call.** Treat handles like
  resource IDs in a URL, not as secrets. Authorization — not obscurity —
  prevents cross-user access.
- **Unauthenticated servers:** handles are bearer tokens → ≥128 bits of
  CSPRNG entropy and a bounded lifetime.
- **Document durability in the tool description** ("browsers expire after 15
  min idle") so the model can plan.
- **Fail legibly.** `browser brw_a1b2c3 has expired` beats a generic error —
  the model can then just call `launch_browser()` again and recover on its own.
- **GC by TTL + an explicit `close_browser()` tool.** Session teardown is not a
  reliable cleanup signal; real clients either never disconnect or disconnect
  constantly.
- **Handles leak into transcripts** — that's more *visibility*, not a new
  vulnerability class. Compare with a leaked `Mcp-Session-Id`, which let any
  authenticated principal hijack the session outright.

📖 https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/seps/2567-sessionless-mcp.md
📖 https://modelcontextprotocol.io/specification/2026-07-28/changelog

### 7.2 Build the browser server (three ways)

Our own miniature Playwright MCP, so the state handling is visible rather than
hidden in someone else's package:

```
launch_browser()                        -> browser_id
navigate(browser_id, url)               -> title
click(browser_id, selector)             -> ok
screenshot(browser_id)                  -> image
close_browser(browser_id)               -> ok
```

Server-side: a `dict[str, Browser]` registry with TTL sweeping, over a real
Playwright instance. Built in all three APIs; client in all three tiers, driving
a full navigate → click → screenshot flow across **separate stateless calls**.

The payoff demo — **two browsers at once**: `launch_browser()` twice, interleave
calls against both handles. Impossible under one session; trivial with handles.
This is the SEP's actual argument — the model can *compose* handles, reason
about them, and hand them off between steps in ways hidden session state never
allowed.

### 7.3 The real `@playwright/mcp`

Connect the official server (already configured in this repo's `.mcp.json` as
`playwright-ai-agents-course`) and inspect how *it* handles lifetime today —
`--isolated`, persistent profiles, and what its tools actually expose. Compare
with our handle-based design and be honest about where the ecosystem hasn't
caught up yet.

Client written in all three tiers against the same third-party server — which
also proves the "any client, any server" claim from the teaching format.

### 7.4 Why this scales

Close the loop on the deployment argument: a server that needed sticky sessions,
a shared session store, and gateway packet inspection now runs behind a plain
round-robin load balancer. Handle → shared browser pool (Redis-keyed registry),
any replica serves any call. Contrast the two deployment diagrams.

📖 https://developers.googleblog.com/scaling-ai-agent-infrastructure-with-the-mcp-stateless-updates/
📖 https://blog.modelcontextprotocol.io/posts/2026-07-28/

---

## Chapter 8 — Migration & deprecations

What to do with an existing Version_2-era server:

- `from mcp.server.fastmcp import FastMCP` → **module removed**. Migrate to
  `from mcp.server import MCPServer`, or to the standalone `fastmcp` package.
  Show both — our V2 lesson code uses the dead import.
- Low-level `@server.list_tools()` decorators → constructor `on_*` handlers.
  `on_set_logging_level`, `on_roots_list_changed`, `on_progress` now raise
  `MCPDeprecationWarning` (SEP-2577).
- Roots / Sampling / Logging → deprecated. Migrations: pass paths as tool params
  or resource URIs; call the LLM API directly; log to `stderr` or OpenTelemetry.
- HTTP+SSE transport → deprecated, move to Streamable HTTP.
- OAuth DCR → deprecated in favour of **Client ID Metadata Documents**.
- `includeContext: "thisServer"/"allServers"` → deprecated.
- Resource-not-found `-32002` → `-32602`; new error allocation policy
  (`-32020`..`-32099` reserved for the spec).
- 12-month deprecation window / feature lifecycle policy.
- How FastMCP 4 serves **both** eras from one deployment.

📖 https://modelcontextprotocol.io/specification/2026-07-28/deprecated
📖 https://modelcontextprotocol.io/specification/2026-07-28/changelog
📖 https://modelcontextprotocol.io/docs/2026-07-28/develop/clients/client-best-practices

---

## Open questions for you

1. **Scope check** — this is now the big one. ~24 lessons × 3 APIs × (server +
   client) ≈ **140 uv projects**. That is a very large lesson. Options:
   (a) build everything, (b) three-way only where the APIs genuinely differ
   (1.x, 5.x, 6.x, 7.x) with FastMCP-only for chapters 2–4, (c) three-way
   servers but a single shared client per lesson.
   I lean **(b)**, and would additionally use **one `pyproject.toml` per
   API-folder** covering both `my_server/` and `my_client/` — that alone halves
   the project count without losing the server+client pairing you asked for.
2. **Order** — I kept A-then-B, with chapter 0 front-loading the protocol shift.
   Alternative: all of Part B first.
3. **Example domain** — reuse V2's stock prices (yfinance) for continuity, or
   something fresh?
4. **LLM client** — V2 clients used OpenAI. Given your LMStudio setup, target
   local `gemma-4-26b-a4b` on `:1234`, or a hosted model?
5. **Auth demo** — OK to ship a JWT-only offline path plus a documented-but-not-
   runnable GitHub OAuth path?
6. **`uv` layout** — one project per API per lesson (isolated, many lockfiles),
   or one shared workspace per chapter with three entry scripts? The second is
   far less filesystem noise but hides the dependency difference between
   `fastmcp` and `mcp`, which is itself a teaching point.
