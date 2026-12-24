# Chapter 7 — Stateful apps on a stateless protocol ⭐

The capstone. A browser is the hardest case for statelessness: expensive to
start, must survive many calls, and is exactly what people used sessions for.

SEP-2567 names `browser_id` alongside `basket_id` as *the* canonical handle
example — so this is the spec's own motivating case, not an analogy.

| Lesson | Topic | Status |
|---|---|---|
| [7.0](./0_the_problem/) | Why the old model broke | ✅ |
| [7.1](./1_handle_pattern/) | The server-minted handle pattern | ✅ |
| [7.2](./2_browser_server/) | Build a browser MCP server | ✅ built (MCPServer) |
| [7.3](./3_real_playwright_mcp/) | The real `@playwright/mcp` | ✅ |
| [7.4](./4_scaling/) | Why this scales | ✅ |

Replaces `Version_2/2_MCP/5_SAMPLES/0_Playwright`.

## Run the demo

```bash
cd 2_browser_server/2_mcpserver
uv sync
uv run playwright install chromium     # once
uv run python server.py                # terminal 1
uv run python client.py                # terminal 2
```

```
browser A: brw_5kezQ5gozorPaaUEWav0kQ
browser B: brw_msKB6cw2g7YwNj0f5sKmLw

interleaved navigation:
  A title -> Library A
  B title -> Library B

interleaved clicks (state persists between calls):
  A title -> Alpha clicked
  B title -> Beta clicked

screenshot A -> 9280 b64 chars
close A -> {'ok': True}

reuse closed handle -> is_error: True
  browser brw_... has expired or does not exist; call launch_browser again
```

**Every one of those calls opened its own connection.** The browsers survived
anyway, because the handle — not the transport — carries the identity. And two
browsers ran at once, which one session could never have done.

---

## What 7.3 found in the wild

Connecting to the real `@playwright/mcp` (August 2026) produced the single best
piece of evidence for this whole chapter:

```
negotiated protocol: 2025-11-25          <- still the OLD spec
24 tools
handle-shaped arguments found: NONE      <- no browser_id anywhere
```

The most widely used MCP server in existence still speaks the pre-2026
protocol, and every one of its 24 tools operates on an implicit "current page".
Our client reached it anyway because `mode="auto"` falls back to the legacy
handshake.

**The spec moved before the servers did.** Plan for a long tail.
