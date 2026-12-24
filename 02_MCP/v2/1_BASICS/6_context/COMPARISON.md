# 1.6 — Comparison

## Getting a Context

```python
# FastMCP — a dependency; excluded from the public tool schema
from fastmcp.dependencies import CurrentContext
from fastmcp.server.context import Context

@mcp.tool
async def index_catalogue(count: int = 3, ctx: Context = CurrentContext()) -> str: ...
```

```python
# MCPServer — a plain type hint
from mcp.server.mcpserver import Context

@server.tool()
async def index_catalogue(ctx: Context, count: int = 3) -> str: ...
```

```python
# low-level — no Context object exists.
# Handlers receive a ServerRequestContext; conveniences are not provided.
async def on_call_tool(ctx, params) -> types.CallToolResult: ...
```

## What each gives you

| | FastMCP | MCPServer | low-level |
|---|---|---|---|
| `ctx.info()` / logging | ✅ (deprecated) | ✅ (deprecated) | manual |
| `ctx.report_progress()` | ✅ | ✅ | `ctx.session.send_progress_notification()` |
| `ctx.read_resource()` | ✅ | ✅ | ❌ |
| `ctx.elicit()` | ✅ | ✅ + `elicit_url()` | ❌ |
| `ctx.input_responses` (MRTR) | guard pattern | ✅ | raw result |
| `ctx.request_state` | ✅ | ✅ | raw `_meta` |
| `ctx.protocol_version` | ✅ | ✅ | ✅ |
| `ctx.sample()` | ❌ removed | ❌ removed | ❌ |

## Gotchas found while writing this lesson

**`read_resource()` returns different shapes:**

```python
result = await ctx.read_resource("library://config")   # FastMCP
json.loads(result.contents[0].content)                 # ResourceResult

contents = await ctx.read_resource("library://config")  # MCPServer
json.loads(list(contents)[0].content)                   # an iterable
```

**`params.meta` is a TypedDict, not an object.** In the low-level server:

```python
token = params.meta.get("progress_token")        # ✅
token = getattr(params.meta, "progress_token")   # ❌ silently None -> no progress
```

That mistake makes progress notifications vanish with no error at all.

## Cost

| | server | client |
|---|---|---|
| 1_fastmcp | 30 | 21 |
| 2_mcpserver | 38 | 30 |
| 3_lowlevel | 48 | 25 |

The low-level column understates it: that server sends progress but has **no**
logging and **no** resource reading, because there is nothing to call.

## Which to pick

If your tools need context at all, use a high-level API. The low-level server
gives you a request context but no conveniences — you would rebuild them.
