# 12 · Agent + MCP — stateless and stateful servers

An agent gets its tools from MCP servers. The code is almost the same for
every server. One question changes it: **does the server remember anything
between two tool calls?**

| Sublesson | Servers | Session |
|---|---|---|
| `1_stateless.py` | calculator (our own) | none held: each tool call connects by itself |
| `2_stateful.py` | Playwright + calculator | one session per server, held open for the whole run |

All servers run over stdio. The scripts start them from `command` + `args`,
so there is nothing to start by hand.

## 1 · Stateless — the normal usage

```python
tools = await MCPAdapter(MCP_CONFIG).list_tools()   # connect, read the tools, disconnect
agent = create_agent(llm, tools=tools)
await agent.ainvoke(...)                             # each tool call connects again
```

`multiply(512.25, 12)` and `add(6147, 4.99)` know nothing about each other. So
it does not matter if they run in one session or in two.

```bash
uv run 1_stateless.py
```

## 2 · Stateful — hold the session open

A browser is stateful. `browser_navigate` opens a page in the MCP session.
`browser_snapshot` sees that page only in the **same** session. A new session
gets a new, empty browser.

```python
mcp = MCPAdapter(ClientGroup.from_config(MCP_CONFIG))
tools = await mcp.list_tools()

async with mcp:          # one session per server, until the block ends
    ...                  # the whole agent run
```

The script first shows the difference without the model. The tools are the
same, only the `async with` changes:

```
No held session:  - Page URL: about:blank
One held session: - Page URL: https://example.com/
```

```bash
uv run 2_stateful.py
```

## Why `"keep_alive": False` for Playwright

Measured with `langchain` 1.4.7 and `fastmcp` 4.1.3, without `async with`:

| Playwright server | What happens between two tool calls |
|---|---|
| stdio, default (`keep_alive` is `True`) | FastMCP keeps the process and its session alive. The page survives. |
| stdio, `"keep_alive": False` | Each tool call starts a new Playwright process, so the snapshot sees `about:blank`. |
| HTTP (`"url"`) | Each tool call is a new MCP session. Playwright gives each session its own browser: `about:blank`. |

With the default, the missing `async with` stays hidden. It shows up when the
same server runs remotely over HTTP. `2_stateful.py` turns `keep_alive` off,
so you see the problem locally. Hold the session for every stateful server,
whatever the transport.
