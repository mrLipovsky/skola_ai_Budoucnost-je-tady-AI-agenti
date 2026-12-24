# Tool Search in the official SDK — not available

There is no tool-search implementation anywhere in `mcp` 2.0.0. Neither
`MCPServer` nor the low-level `Server` has anything equivalent.

## Hand-rolled equivalent (~40 lines)

You can rebuild it, and it is worth seeing how little magic there is:

```python
import json
from mcp.server import MCPServer

server = MCPServer("catalogue")
REGISTRY: dict[str, dict] = {}      # name -> {description, schema, fn}

def register(name, description, schema, fn):
    REGISTRY[name] = {"description": description, "schema": schema, "fn": fn}

@server.tool()
def search_tools(query: str, max_results: int = 5) -> str:
    """Find tools matching a query."""
    q = query.lower()
    hits = [
        {"name": n, "description": m["description"], "inputSchema": m["schema"]}
        for n, m in REGISTRY.items()
        if q in n.lower() or q in m["description"].lower()
    ][:max_results]
    return json.dumps(hits)

@server.tool()
def call_tool(name: str, arguments: dict) -> str:
    """Invoke a tool discovered via search_tools."""
    if name not in REGISTRY:
        raise ValueError(f"unknown tool: {name}")
    return REGISTRY[name]["fn"](**arguments)
```

## What you lose

| | FastMCP | hand-rolled |
|---|---|---|
| Regex search | ✅ | ✅ (trivial) |
| **BM25 relevance ranking** | ✅ | ✗ you would vendor an implementation |
| `always_visible` pinning | ✅ | manual |
| Respects auth/visibility filters | ✅ automatic | you must re-apply them in `search_tools` **and** `call_tool` |
| Original tools still individually callable | ✅ | ✗ they never existed as real tools |

That last row is the important one. FastMCP's transform only changes
*discovery* — the 60 tools remain real, and a client that already knows a name
can still call it directly. The hand-rolled version collapses them into a
registry behind two tools, so anything that enumerated them breaks.
