# 2 — Custom tools

Custom tools are ordinary LangChain `@tool` functions passed via
`create_deep_agent(tools=[...])`.

Important: they are **additive** — the built-in harness tools
(`write_todos`, filesystem, `task`) stay available. The agent freely mixes
your domain tools (here: mock `get_weather` / `get_stock_price`) with the
built-ins (it writes its summary with `write_file`).

This lesson also shows step-by-step **streaming**
(`agent.stream(..., stream_mode="updates")`) instead of a single `invoke`.

## Run

```bash
uv run main.py
```
