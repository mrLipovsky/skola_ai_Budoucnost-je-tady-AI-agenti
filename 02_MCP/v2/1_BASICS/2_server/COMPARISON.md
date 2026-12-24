# 1.2 — Comparison

## What is the same

All three expose `name`, `version`, `instructions`, and report protocol
`2026-07-28` through `server/discover`.

## What is different

### Constructor

```python
# FastMCP — presentation & behaviour knobs
FastMCP(name=..., version=..., instructions=..., website_url=...,
        mask_error_details=True,      # hide internal errors
        transforms=[...],             # chapter 2
        providers=[...],              # chapter 3
        list_page_size=100)
```

```python
# MCPServer — v2 protocol knobs
MCPServer(name=..., version=..., instructions=..., website_url=...,
          extensions=[...],           # tasks etc. (chapter 6.6)
          cache_hints={...},          # ttlMs / cacheScope (chapter 6.5)
          subscriptions=...,          # subscriptions/listen (chapter 6.4)
          request_state_security=..., # MRTR state signing (chapter 6.3)
          middleware=[...])
```

```python
# low-level — identity assembled manually
Server("name", version="1.0.0", instructions="...", on_list_tools=...)
server.create_initialization_options()   # what server/discover reports
server.get_capabilities()
```

The split is telling: **FastMCP's extras are about presentation**, the
**official server's extras are about the protocol**.

Transports (`run()`, Streamable HTTP, mounting into Starlette) are compared in
[1.1](../1_transports/COMPARISON.md).

## Cost

| | server | client |
|---|---|---|
| 1_fastmcp | 16 | 14 |
| 2_mcpserver | 16 | 17 |
| 3_lowlevel | 34 | 20 |

## Which to pick

Need error masking? **FastMCP**. Need protocol-level control (extensions,
cache hints, subscriptions)? **MCPServer**. Need to assemble identity and
capabilities by hand? **low-level**.
