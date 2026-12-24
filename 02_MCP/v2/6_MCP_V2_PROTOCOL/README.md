# Chapter 6 — The 2026-07-28 protocol

Here we drop below the API surface. Low-level leads, because it is the only
place the wire format is visible.

| Lesson | Topic | Status |
|---|---|---|
| [6.1](./1_stateless_core/) | Stateless core & the handle pattern | ✅ built (MCPServer) |
| [6.2](./2_discovery/) | `server/discover` | ✅ built (low-level) |
| [6.3](./3_mrtr/) | ⭐ Multi Round-Trip Requests | ✅ built (MCPServer) |
| [6.4](./4_subscriptions/) | `subscriptions/listen` | ✅ built (MCPServer) |
| [6.5](./5_caching/) | `ttlMs` / `cacheScope` | ✅ built (MCPServer) |
| [6.6](./6_tasks/) | Tasks extension | ✅ built (MCPServer) |

📖 https://modelcontextprotocol.io/specification/2026-07-28/basic/index

---

## 6.1 — Stateless core

```bash
cd 1_stateless_core/2_mcpserver && uv sync
uv run python server.py        # terminal 1
uv run python client.py        # terminal 2
```

The client opens a **new connection for every single call** and still keeps two
independent baskets straight:

```
basket A: bsk_wzyfsqj5nvKgQlSBW1H0FQ
basket B: bsk_ZQ29u7f2taTpdsKc-ACHmA
  add shoes  -> ['shoes']
  add hat    -> ['hat']
  add socks  -> ['shoes', 'socks']
checkout A -> {'checked_out': ['shoes', 'socks']}
reuse dead handle -> is_error: True
  basket bsk_... has expired or does not exist; call create_basket again
```

**Gotcha found while building this:** a bare `-> dict` return annotation
produces **no `outputSchema`**, so `result.structured_content` is `None`.
Declare a Pydantic model if you want structured output.

## 6.2 — Discovery

```bash
cd 2_discovery/3_lowlevel && uv sync && uv run python client.py
```

```
=== server/discover ===
supportedVersions: ['2026-07-28']
capabilities: ... tools=ToolsCapability(list_changed=False) ... extensions=None tasks=None
ttl_ms: 0 | cache_scope: private
negotiated: 2026-07-28
```

No `initialize`. No `notifications/initialized`. `discover()` then `adopt()`.
The field is `supported_versions` (not `protocol_versions`), and
`DiscoverResult` is itself cacheable.

## 6.3 — MRTR ⭐

```bash
cd 3_mrtr/2_mcpserver && uv sync && uv run python client.py
```

```
  [round 1] server asks: How many days do you want 'Dune'?
  [round 2] 'Dune' borrowed for 14 days
```

The flow:

```
round 1:  tools/call                      -> resultType: "input_required"
                                             inputRequests: {"loan": ElicitRequest}
                                             requestState: "Dune"
round 2:  tools/call + inputResponses     -> resultType: "complete"
```

**The big finding.** `ctx.elicit()` still exists, but it uses the OLD
server-initiated back-channel and **fails outright** on a stateless transport:

```
MCPError: Cannot send 'elicitation/create': this transport context has no
          back-channel for server-initiated requests.
```

That error *is* the lesson. Returning `InputRequiredResult` is the 2026-07-28
way. On the client, `mcp/client/_input_required.py` automates the retry — give
it an `elicitation_callback` and the round-trip is invisible.

## 6.5 — Caching

```bash
cd 5_caching/2_mcpserver && uv sync && uv run python client.py
```

```
cache hints per method:
  tools/list                   ttl_ms=300000     scope=public   (300s)
  resources/list               ttl_ms=0          scope=private  (always stale)
  resources/templates/list     ttl_ms=300000     scope=public   (300s)
  resources/read               ttl_ms=5000       scope=private  (5s)
```

Every **cacheable** method (`tools/list`, `prompts/list`, `resources/list`,
`resources/read`, `resources/templates/list`, `server/discover`) now returns
`ttlMs` and `cacheScope`. Set defaults with `cache_hints={...}`; anything you
omit defaults to `ttl_ms=0, scope="private"` — note `resources/list` above,
which we deliberately left unconfigured.

`tools/call` is **not** cacheable: it has side effects.

TTLs complement `listChanged` notifications — the notification says "changed
now", the TTL says "you may skip asking for a while". Deterministic
`tools/list` ordering (also new) is what makes both that cache and the LLM
prompt cache actually hit.

## 6.4 — Subscriptions

```bash
cd 4_subscriptions/2_mcpserver && uv sync
uv run python server.py        # terminal 1
uv run python client.py        # terminal 2
```

```
subscribed; waiting for events...

writer: add_book('Neuromancer')
  [event] ResourcesListChanged
  [event] ResourceUpdated library://books
writer: announce_new_tool()
  [event] ToolsListChanged
```

`subscriptions/listen` replaces **two** things: the HTTP GET endpoint that used
to carry server→client messages, and `resources/subscribe`/`unsubscribe`. One
long-lived POST-response stream, with explicit per-type opt-in:

```python
async with client.listen(
    tools_list_changed=True,
    resources_list_changed=True,
    resource_subscriptions=["library://books"],
) as subscription:
    async for event in subscription: ...
```

A server **must not** push you anything you did not ask for. Notice the events
in the demo are triggered by a *different connection* — that is the point.

Request-scoped notifications (progress, message) do **not** travel here; they
still ride the response stream of the request they belong to.

## 6.6 — Tasks (extension)

```bash
cd 6_tasks/2_mcpserver && uv sync && uv run python client.py
```

```
advertised extensions: {'com.example/tasks-demo': {}}
started task: tsk_doI0sFi4IHPsleU8
  poll 1: status=working progress=1/3
  poll 2: status=working progress=2/3
  poll 3: status=completed progress=3/3

result -> report with 3 pages
```

Tasks left the core protocol for the `io.modelcontextprotocol/tasks` extension:
polling via `tasks/get`, `tasks/update` for client→server input, no
`tasks/list`, and servers may return a task handle unsolicited.

Note a task id **is** a server-minted handle — this composes directly with 6.1.

You build it by subclassing `Extension`:

```python
class TasksExtension(Extension):
    identifier = "com.example/tasks-demo"      # reverse-DNS; advertised in capabilities
    def tools(self):   return [ToolBinding(fn=start_report)]
    def methods(self): return [MethodBinding(method="tasks/get",
                                             params_type=TaskGetParams,
                                             handler=handle_task_get)]
```

### Three traps this lesson walked into

1. **Every request needs the stateless envelope.** Calling an extension method
   by hand fails until `params._meta` carries
   `io.modelcontextprotocol/protocolVersion` and `…/clientCapabilities`. The
   high-level helpers stamp these for you; raw calls do not. This is the
   clearest possible demonstration of what "stateless" means — there is no
   session holding your identity, so it rides along on every call.
2. **Params are camelCase on the wire.** Send `taskId`, not `task_id` — the
   server validates against the model's aliases.
3. **A handler must return a `types.Result`**, not a bare `BaseModel`; every
   2026-07-28 result carries `resultType`. Getting this wrong surfaces as an
   opaque `Invalid request parameters`.

Also: an extension tool that starts background work must be `async` —
a sync function has no running event loop and `asyncio.create_task()` fails.
