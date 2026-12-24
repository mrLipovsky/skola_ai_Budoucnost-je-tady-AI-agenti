# 1.5 — Comparison

## Same

```python
@mcp.prompt                     # FastMCP
def review_book(title: str, tone: str = "neutral") -> str: ...

@server.prompt()                # MCPServer
def review_book(title: str, tone: str = "neutral") -> str: ...
```

Both introspect the signature to build the argument list, and both wrap a
returned `str` into a single `user` message.

## Different

Low-level declares arguments by hand and builds the message objects:

```python
types.Prompt(
    name="review_book",
    description="Draft a book review.",
    arguments=[
        types.PromptArgument(name="title", description="Book title", required=True),
        types.PromptArgument(name="tone", description="Review tone", required=False),
    ],
)

return types.GetPromptResult(
    messages=[types.PromptMessage(
        role="user", content=types.TextContent(type="text", text=text)
    )]
)
```

Note `required=` must be set explicitly — nothing infers it from a default.

## Cost

| | server | client |
|---|---|---|
| 1_fastmcp | 16 | 18 |
| 2_mcpserver | 16 | 21 |
| 3_lowlevel | 60 | 23 |

## Which to pick

Either high-level API. Prompts are the least divergent feature in the course.
