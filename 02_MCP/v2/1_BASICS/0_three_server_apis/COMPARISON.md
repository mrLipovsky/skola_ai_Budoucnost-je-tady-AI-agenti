# 1.0 — Comparison

## 1. What is the same

All three:

- expose one tool named `add` with the same JSON Schema,
- speak protocol **2026-07-28** over **stdio**,
- return `5` for `add(2, 3)`,
- interoperate with *any* of the three clients.

The wire bytes are identical. Only the authoring experience differs.

## 2. What is different

### Declaring the tool

```python
# 1_fastmcp — schema inferred from type hints, docstring becomes description
@mcp.tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
```

```python
# 2_mcpserver — same idea, note the CALL: @server.tool() not @server.tool
@server.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
```

```python
# 3_lowlevel — you write the schema and the dispatch yourself
TOOLS = [types.Tool(
    name="add",
    description="Add two numbers.",
    inputSchema={
        "type": "object",
        "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
        "required": ["a", "b"],
    },
)]

async def on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)

async def on_call_tool(ctx, params) -> types.CallToolResult:
    if params.name != "add":
        raise ValueError(f"unknown tool: {params.name}")
    args = params.arguments or {}
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=str(args["a"] + args["b"]))]
    )

server = Server("hello-lowlevel", on_list_tools=on_list_tools, on_call_tool=on_call_tool)
```

⚠️ `@mcp.tool` (FastMCP, no parens) vs `@server.tool()` (MCPServer, with parens).
Easy to get wrong when switching between them.

### Starting the server

```python
mcp.run(show_banner=False)                    # 1_fastmcp
server.run(transport="stdio")                 # 2_mcpserver

async with stdio_server() as (read, write):   # 3_lowlevel
    await server.run(read, write, server.create_initialization_options())
```

### Connecting a client

```python
# 1_fastmcp — a path string is enough
async with Client("server.py") as client:
    result = await client.call_tool("add", {"a": 2, "b": 3})
    print(result.data)          # 5   <- structured output unwrapped
```

```python
# 2_mcpserver — build the transport explicitly
params = StdioServerParameters(command=sys.executable, args=["server.py"])
async with Client(stdio_client(params)) as client:
    result = await client.call_tool("add", {"a": 2, "b": 3})
    print(result.content[0].text)      # "5"
    print(result.structured_content)   # {'result': 5}
```

```python
# 3_lowlevel — manage streams and version negotiation yourself
async with stdio_client(params) as (read, write):
    async with ClientSession(read, write) as session:
        discovered = await session.discover()   # server/discover
        session.adopt(discovered)
        result = await session.call_tool("add", {"a": 2, "b": 3})
        print(result.content[0].text)           # "5"
```

### Result ergonomics

| | `add(2,3)` returns |
|---|---|
| `fastmcp.Client` | `result.data` → `5` (a real `int`) |
| `mcp.client.Client` | `result.content[0].text` → `"5"`, `result.structured_content` → `{'result': 5}` |
| `ClientSession` | `result.content[0].text` → `"5"` |

## 3. What it costs

Lines of code for identical behaviour (excluding docstrings/comments):

| | server | client | total |
|---|---|---|---|
| 1_fastmcp | 8 | 9 | **17** |
| 2_mcpserver | 8 | 13 | **21** |
| 3_lowlevel | 34 | 17 | **51** |

The low-level server is ~4× the code, and every line of it is schema plumbing
and dispatch that the other two generate for you.

## 4. Which to pick

- **FastMCP** — most features, least ceremony. Costs the biggest dependency tree.
- **MCPServer** — nearly the same ergonomics on a stable release, smaller
  dependency tree, but no transforms/skills/versioning and no per-tool auth.
- **low-level Server** — only when you need to control the wire: custom
  transports, custom routing, or building a framework of your own.

## 5. Cross-check: any client, any server

Verified over real stdio subprocesses — all 9 combinations return `5`:

| Client ↓ / Server → | FastMCP | MCPServer | low-level |
|---|---|---|---|
| `fastmcp.Client` | ✅ | ✅ | ✅ |
| `mcp.client.Client` | ✅ | ✅ | ✅ |
| `ClientSession` | ✅ | ✅ | ✅ |

### ⚠️ Gotcha: `result.data` is not portable

`result.content[0].text` is `"5"` in all nine cases — that is the wire. But
`fastmcp.Client`'s convenience accessor `.data` depends on what the *server*
declared:

| `fastmcp.Client` → | `.data` |
|---|---|
| FastMCP server | `5` |
| MCPServer server | `addOutput(result=5)` — a generated dataclass, use `.result` |
| low-level server | `None` — our server declares no `outputSchema` |

`.data` is derived from the tool's **output schema**. Our low-level server sends
plain `TextContent` with no schema, so there is nothing to deserialise and
`.data` is `None` — even though the call fully succeeded.

**Lesson:** when writing a client against servers you do not control, read
`result.content`. Reach for `.data` / `.structured_content` only when you know
the server publishes an output schema.

Try it — point `1_fastmcp/client.py` at `../3_lowlevel/server.py`:

```python
async with Client("../3_lowlevel/server.py") as client:
    ...
```

It works, because MCP is a protocol, not a library.
