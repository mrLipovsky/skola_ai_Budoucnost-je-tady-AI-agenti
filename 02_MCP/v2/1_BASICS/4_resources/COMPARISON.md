# 1.4 — Comparison

## Same

Both high-level APIs use an identical decorator shape — a `{param}` in the URI
makes it a template:

```python
@mcp.resource("library://config", mime_type="application/json")      # static
@mcp.resource("library://books/{book_id}", mime_type="application/json")  # template
```

`@server.resource(...)` is character-for-character the same.

## Different

Only the low-level server, and the difference is large: **three handlers, and
you parse the template yourself.**

```python
async def on_read_resource(ctx, params) -> types.ReadResourceResult:
    uri = str(params.uri)
    if uri == "library://config":
        return ...
    prefix = "library://books/"
    if uri.startswith(prefix):          # <- manual template matching
        book_id = uri[len(prefix):]
        ...
    raise ValueError(f"resource not found: {uri}")

Server("res-lowlevel",
       on_list_resources=...,
       on_list_resource_templates=...,   # separate RPC!
       on_read_resource=...)
```

A real implementation would need proper RFC 6570 URI-template matching; the
decorators give you that for free.

## Cost

| | server | client |
|---|---|---|
| 1_fastmcp | 24 | 19 |
| 2_mcpserver | 24 | 26 |
| 3_lowlevel | 71 | 25 |

## Which to pick

Either high-level API. The low-level version exists here only to show what is
being generated for you.
