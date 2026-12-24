# Chapter 4 — Component versioning *(FastMCP-only)*

📖 https://gofastmcp.com/servers/versioning

Two implementations of **one tool name**, served side by side.

> ⚠️ This is **not** protocol versioning. Chapter 6 covers `2026-07-28` — the
> wire format. This chapter is about *your* API surface. Same word, unrelated
> concepts.

## Run

```bash
cd 1_fastmcp && uv sync && uv run python client.py
```

```
tools exposed: ['shipping_quote']
default        -> v2: 10.00 EUR (express=False)
version='1.0'  -> v1: 10.00 EUR
version='2.0'  -> v2: 18.00 EUR (express=True)

--- behind VersionFilter(version_lt='2.0') ---
default        -> v1: 10.00 EUR
version='2.0'  -> refused: ToolError
```

Note the catalogue shows **one** tool, not two. Versions are a dimension of a
component, not separate components.

## Rules

- **Default resolves to the highest version.**
- **All-or-nothing:** for a given name, version every implementation or none.
  Mixing a versioned and an unversioned component with the same name raises
  `ValueError`.
- Clients pin with `call_tool(..., version="1.0")`, or over the wire with
  `_meta.fastmcp.version`.
- Ordering is semantic for PEP 440 (`"1" < "2" < "10"`), lexicographic
  otherwise — so ISO dates sort correctly too.

## VersionFilter

```python
api_v1.add_transform(VersionFilter(version_lt="2.0"))
api_v2.add_transform(VersionFilter(version_gte="2.0"))
```

One codebase, two frozen API surfaces. `include_unversioned=True` (the default)
keeps unversioned components visible in both.

## The alternative, if you are not using FastMCP

Name the new tool `shipping_quote_v2`. It works, and it is what most servers
do — but the catalogue now carries both forever, the model must choose between
near-identical names, and nothing tells a client they are the same operation.
