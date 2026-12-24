# 1.3 — Comparison

## Same

Two tools, same schemas, same results, `readOnlyHint` on both.

## Different

### Declaring

```python
@mcp.tool(annotations={"readOnlyHint": True})          # FastMCP
def search_books(query: str) -> list[Book]: ...

@server.tool(annotations={"readOnlyHint": True})       # MCPServer  (note ())
def search_books(query: str) -> list[Book]: ...
```

Low-level: you write `inputSchema` *and* `outputSchema` by hand, then dispatch:

```python
if params.name == "search_books": ...
elif params.name == "get_book": ...
else: raise ValueError(...)
```

### Errors

| | how a tool fails |
|---|---|
| FastMCP | `raise ToolError("...")` — message always reaches the client, even with `mask_error_details=True` |
| MCPServer | `raise ValueError("...")` — wrapped as `Error executing tool get_book: ...` |
| low-level | build it yourself: `CallToolResult(isError=True, content=[...])` |

Note the different client-visible text for the same failure:

```
FastMCP    : no such book: nope
MCPServer  : Error executing tool get_book: no such book: nope
low-level  : no such book: nope
```

### Structured output

FastMCP and MCPServer derive `outputSchema` from the return type hint
automatically. Low-level does not — if you omit `outputSchema`, the result has
no `structuredContent` and `fastmcp.Client.data` is `None`.

## Cost

| | server | client |
|---|---|---|
| 1_fastmcp | 30 | 19 |
| 2_mcpserver | 30 | 22 |
| 3_lowlevel | 82 | 24 |

The low-level server is **~2.7× longer**, almost entirely schema literals.

## Which to pick

For ordinary tools the two high-level APIs are equivalent — pick on the other
axes (chapter 5's per-tool auth is the real differentiator). Low-level only if
you need a schema the introspection cannot express.
