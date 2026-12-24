# Chapter 2 — Transforms *(FastMCP-only)*

A **transform** lets the server decide how its capabilities are *presented* to a
client, without changing what they are. This concept does not exist in the
official SDK at all.

| Lesson | Topic |
|---|---|
| [2.1](./1_tool_search/) | Tool Search — stop shipping 60 schemas |
| [2.2](./2_resources_as_tools/) | Resources as tools |
| [2.3](./3_prompts_as_tools/) | Prompts as tools |

## 2.1 — Tool Search

```bash
cd 1_tool_search/1_fastmcp && uv sync && uv run python client.py
```

```
WITHOUT tool search: 60 tools, ~11,940 chars of schema
WITH tool search:    3 tools, ~1,172 chars of schema
  exposed: ['monitoring_heartbeat', 'search_tools', 'call_tool']

search_tools(pattern='invoice') -> [{'name': 'billing_create_invoice', ...}]
call_tool(billing_create_invoice) -> billing_create_invoice ran on 'ACME'
```

**A 90% cut in catalogue size.** The transform swaps the listing for two
synthetic tools; the original 60 stay individually callable — it controls
*discovery*, not access.

- `RegexSearchTransform` — substring/regex, zero overhead. Its search tool takes
  **`pattern`**, not `query`.
- `BM25SearchTransform` — Okapi BM25 relevance ranking, better for
  natural-language queries.
- `always_visible=[...]` pins essential tools into the listing.

⚠️ Argument names differ between the two strategies — read `list_tools()`
rather than assuming.

See [`NOT_SUPPORTED.md`](./NOT_SUPPORTED.md) for the ~40-line hand-rolled
equivalent and exactly what it costs you.

## 2.2 / 2.3 — Resources and prompts as tools

Many clients support **only tools**. These transforms wrap the other primitives:

```python
mcp.add_transform(ResourcesAsTools(mcp))   # -> list_resources, read_resource
mcp.add_transform(PromptsAsTools(mcp))     # -> list_prompts, get_prompt
```

Both take a **server**, not a provider — the generated tools call back through
the middleware chain, so auth and rate limiting still apply. Generated tools
carry `readOnlyHint=True` so clients like Cursor can auto-approve them.

Of the three transforms these two are the easiest to replicate by hand (two
ordinary tools wrapping the managers) — which is exactly why they are worth
seeing: the value is in not writing them.
