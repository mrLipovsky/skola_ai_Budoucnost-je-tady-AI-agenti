# 7.3 — The real `@playwright/mcp`

We built a handle-based browser server in [7.2](../2_browser_server/). Now
connect to the **actual** Playwright MCP server — the one already configured in
this repo's `.mcp.json` as `playwright-ai-agents-course` — and see how it does
it today.

There is no `server.py` here. The server is `npx @playwright/mcp@latest`.

```bash
cd 2_mcpserver && uv sync && uv run python client.py
```

## What we found (August 2026)

```
negotiated protocol: 2025-11-25
server: Playwright 1.63.0-alpha-2026-08-05

24 tools:
  - browser_close, browser_navigate, browser_click, browser_snapshot,
    browser_take_screenshot, browser_tabs, browser_evaluate, ...

handle-shaped arguments found: NONE
```

Three things worth sitting with.

### 1. It still speaks `2025-11-25`

A current build of the most widely used MCP server in existence has **not**
migrated to 2026-07-28. Our client reached it anyway, because `mode="auto"`
probes `server/discover` and falls back to the legacy `initialize` handshake:

```python
Client(transport)                  # mode="auto" — probe, then fall back
Client(transport, mode="legacy")   # force the old handshake
```

This is the migration story from [chapter 8](../../8_MIGRATION/) working in your
favour: **new clients keep talking to old servers.** Expect a long tail — plan
for it rather than assuming everything is on the new spec.

### 2. Not one tool takes a handle

We scanned all 24 tool schemas for any argument resembling
`browser` / `session` / `context` / `tab`. There are none. Every tool operates
on an implicit "current page" owned by the server process:

```js
await page.goto('data:text/html,...');   // which page? THE page.
```

That is precisely the design [7.0](../0_the_problem/) describes — the one the
stateless spec makes untenable. Compare with 7.2:

| | `@playwright/mcp` today | our 7.2 server |
|---|---|---|
| Browser identity | implicit, one per server process | explicit `browser_id` |
| Two browsers at once | ✗ | ✅ |
| Survives a load balancer | ✗ needs affinity | ✅ any replica |
| Lifetime | tied to process / `--isolated` | documented TTL + `close_browser()` |
| Expiry error | — | `browser brw_… has expired; call launch_browser again` |

### 3. State did survive our two calls

```
navigate -> await page.goto('data:text/html,...')
snapshot -> Page Title: Handle Test
```

Two separate `tools/call` requests, and the second saw the first's page —
because the browser is process-global. On one local stdio process that works
fine. It is exactly what breaks behind a round-robin load balancer, which is
[7.4](../4_scaling/)'s argument.

## The honest read

`@playwright/mcp` is not broken, and this is not a criticism. It is a local
stdio tool where "one server process, one browser" is a perfectly reasonable
model, and `--isolated` gives you a clean profile per run.

But it shows the ecosystem gap plainly: **the spec moved before the servers
did.** When this server migrates, the tools will need handle arguments — or it
stays a single-browser, single-replica tool forever. Watching which way it goes
is a good way to understand how the stateless transition actually plays out in
practice.

## Try it yourself

Change the tool loop in `client.py` to print full schemas:

```python
for t in listed.tools:
    print(t.name, json.dumps(t.input_schema, indent=2))
```

Then ask: which of these 24 tools would need a `browser_id` parameter to work
behind a load balancer? (Answer: all of them except `browser_close`, which
would need it too — just to know *what* to close.)
