# 7.0 — The problem

## The Version_2 mental model

In `Version_2/2_MCP/5_SAMPLES/0_Playwright` the browser stayed open because
**the connection stayed open**:

```
client connects ──────────────────────────────────► session starts
   navigate()      ─┐
   click()          ├─ same session, same browser
   screenshot()    ─┘
client disconnects ───────────────────────────────► browser dies
```

## Why it breaks under 2026-07-28

There is no `Mcp-Session-Id` and no sticky routing. So:

**1. Horizontal scaling kills you.**

```
navigate()   ──► load balancer ──► replica A   (browser lives here)
click()      ──► load balancer ──► replica B   ✗ no browser
```

**2. Lifetime was never actually defined.** The ecosystem's own complaint: a
Playwright MCP server that tied a browser to "the session" might keep it alive
for the whole chat (good) *or* throw it away after every tool call — and
nothing in the protocol told you which. Two servers could both be "correct" and
behave completely differently.

**3. One session meant one browser.** No way to drive two at once.

## The distinction that resolves it

> **The protocol lost its session. The application did not lose its state.**

Those are different layers. Your server process can hold a browser, a database
connection, anything it likes. What changed is that the *link* between a call
and that state is now **explicit** — an argument — instead of hidden in the
transport.

**Next:** [7.1 The handle pattern](../1_handle_pattern/)
