# 7.4 — Why this scales

## Before: sessions

```
                    ┌─────────────────────────────┐
   client ──────────► gateway (inspects packets,  │
                    │ needs sticky routing)       │
                    └──────┬──────────────────────┘
                           │ MUST return to the same replica
                    ┌──────▼──────┐   ┌─────────────┐
                    │  replica A  │   │  replica B  │
                    │  browser ✓  │   │  browser ✗  │
                    └─────────────┘   └─────────────┘
                    + shared session store
```

Requirements: sticky sessions, a session store, and a gateway that understands
MCP framing well enough to route on `Mcp-Session-Id`.

## After: handles

```
   client ──────────► plain round-robin load balancer
                           │
                    ┌──────┴──────┬─────────────┐
              ┌─────▼─────┐ ┌─────▼─────┐ ┌─────▼─────┐
              │ replica A │ │ replica B │ │ replica C │
              └─────┬─────┘ └─────┬─────┘ └─────┬─────┘
                    └─────────────┼─────────────┘
                          shared browser pool
                          (keyed by handle)
```

Any replica serves any request. The load balancer needs to know nothing about
MCP. This is the deployment argument behind the whole revision.

## Making 7.2 production-shaped

Our `SESSIONS: dict[str, Session]` is process-local — fine for one replica, not
for several. Two ways to fix it:

1. **Shared pool.** Browsers live in a dedicated browser service (or a
   Playwright grid). The registry becomes Redis: `handle -> browser endpoint`.
   Any MCP replica connects to the right browser on demand.
2. **Routable handles.** Encode the owning replica in the handle
   (`brw_<replica>_<random>`) and let the LB route on it. Cheaper, but it
   reintroduces affinity — and the SEP warns against encoding structure into
   handles, so keep the random part authoritative and treat the prefix as a
   hint only.

Either way the TTL sweep must move with the registry, or you leak browsers.

## The rule to remember

> Stateless **protocol**, stateful **application**, explicit **handle**.

📖 https://developers.googleblog.com/scaling-ai-agent-infrastructure-with-the-mcp-stateless-updates/
