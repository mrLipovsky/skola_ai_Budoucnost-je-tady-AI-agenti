# 1 — Basics

The smallest possible deep agent: `create_deep_agent(model, system_prompt)`.

Even with **no tools passed in**, the agent gets the whole harness:

- a **virtual filesystem** (`ls`, `read_file`, `write_file`, `edit_file`,
  `delete`, `glob`, `grep`) — with the default `StateBackend` the "files" live
  in the agent's LangGraph state (`result["files"]`), not on your disk
- `execute` — shell commands. With a normal backend it only returns an
  error; it runs when the backend is a sandbox
- `task` — sub-agent delegation (lesson 7)

**Planning is opt-in since deepagents 0.7.** This lesson adds
`middleware=[TodoListMiddleware()]`, which gives the agent `write_todos`: it
plans multi-step work as a todo list (visible in `result["todos"]`). Without
the middleware, a prompt that asks for a plan gets none.

`create_deep_agent` returns a normal LangGraph `CompiledStateGraph`, so it is
invoked with the usual `{"messages": [...]}` input.

## Run

```bash
uv run main.py
```

(The `model.py` helper asks the AI gateway for the alias
`unsloth-gemma4-26b`. Start the gateway first — see the
[folder README](../README.md).)
