# 7.1 — The server-minted handle pattern

📖 https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/seps/2567-sessionless-mcp.md

## The shape

A tool mints an opaque handle; the model passes it back as an ordinary argument.

```
→ tools/call  { "name": "launch_browser", "arguments": {} }
← result      { "structuredContent": { "browser_id": "brw_a1b2c3" } }

→ tools/call  { "name": "navigate",
                "arguments": { "browser_id": "brw_a1b2c3",
                               "url": "https://example.com" } }
```

This is just what HTTP APIs have always done — Linear returns an issue id,
Stripe a customer id, GitHub a PR number.

## The rules

| Rule | Why |
|---|---|
| **Opaque handles.** `brw_a1b2c3`, never `browser_user42_2026-08-11` | Encoded structure invites forgery and leaks internals |
| **Validate `(handle, auth_context)` on every call** | Handles are resource IDs, not secrets. Authorization prevents cross-user access — not obscurity |
| **Unauthenticated servers: ≥128 bits CSPRNG entropy + bounded lifetime** | There the handle *is* a bearer token, like a password-reset link |
| **Document durability in the tool description** | "Browsers expire after 15 minutes idle" lets the model plan |
| **Fail legibly** | `browser brw_a1b2c3 has expired` beats a generic error — the model recovers by itself |
| **GC by TTL + an explicit `close_*()` tool** | Session teardown is not a reliable signal: clients either never disconnect or disconnect constantly |

In [7.2](../2_browser_server/) every one of these is a line of code:

```python
browser_id = "brw_" + secrets.token_urlsafe(16)   # opaque, 128+ bits

async def _get(browser_id: str) -> Session:
    await _sweep()                                 # TTL GC
    session = SESSIONS.get(browser_id)
    if session is None:
        raise ValueError(                          # legible failure
            f"browser {browser_id} has expired or does not exist; "
            "call launch_browser again"
        )
    session.touched = time.time()
    return session
```

## What you gain

Handles are **visible to the model**, and that turns out to be a feature:

- it can run **two browsers at once** and keep them straight,
- it can hand a handle from one step to another,
- it can reason about what is shared and what is isolated,
- list endpoints become cacheable across what used to be session boundaries.

Hidden session state allowed none of that.

## The honest downside

Handles land in chat transcripts, where session IDs never did. The SEP's answer:
that is increased **visibility**, not a new vulnerability class — and a leaked
`Mcp-Session-Id` was worse, because it let any authenticated principal hijack
the whole session. Authenticated servers must still authorize every call.

**Next:** [7.2 Build the browser server](../2_browser_server/)
