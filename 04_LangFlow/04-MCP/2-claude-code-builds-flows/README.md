# 2 — Claude Code builds flows (lfx-mcp)

The opposite direction of the previous lesson: instead of *calling* a flow as a tool,
the agent gets **full programmatic control of LangFlow** — it can create, wire, run,
modify and export flows. The `lfx-mcp` binary (ships with the `lfx` package, 1.11+)
is a stdio MCP server that translates 33 MCP tools into LangFlow REST API calls.

Docs: `https://docs.langflow.org/langflow-mcp-client`

## Setup

Needs `uv` on the host (the client spawns `uvx --from lfx lfx-mcp` as a subprocess —
there is no HTTP port).

`lfx-mcp` authenticates with a LangFlow API key. Even with
`LANGFLOW_SKIP_AUTH_AUTO_LOGIN=true` you want a real one, because a *wrong* key is
actively rejected (403). Creating one needs a single call (no auth required in this
setup):

```bash
curl -X POST http://localhost:7860/api/v1/api_key/ \
  -H "Content-Type: application/json" -d '{"name":"lfx-mcp-course"}'
# → {"api_key": "sk-...", ...}
```

This repo already registers the server in the root `.mcp.json`:

```json
"langflow-builder": {
  "command": "uvx",
  "args": ["--from", "lfx", "lfx-mcp"],
  "env": {
    "LANGFLOW_SERVER_URL": "http://localhost:7860",
    "LANGFLOW_API_KEY": "sk-..."
  }
}
```

## The 33 tools

| Group | Tools |
| --- | --- |
| Flows | `create_flow`, `create_flow_from_spec`, `update_flow_from_spec`, `list_flows`, `get_flow_info`, `duplicate_flow`, `rename_flow`, `delete_flow`, `export_flow` |
| Components | `search_component_types`, `describe_component_type`, `components`, `add_component`, `remove_component`, `configure_component`, `list_components`, `get_component_info`, `freeze_component`, `unfreeze_component` |
| Connections | `connect_components`, `disconnect_components` |
| Execution | `run_flow`, `build_flow`, `validate_flow`, `get_build_results`, `get_component_output` |
| Starter projects | `list_starter_projects`, `use_starter_project` |
| Utility | `layout_flow`, `notify_done`, `batch`, `login`, `run_assistant` (asks the server-side LangFlow Assistant to build or edit a flow; not in lfx 1.11) |

Two ways to build: **one-shot** with `create_flow_from_spec` (compact text spec of
nodes/edges/config), or **step-by-step** with
`create_flow → add_component → configure_component → connect_components`. The
`batch` tool chains steps in one call using `$N.field` references to earlier results.

## Demo — the session that produced `Built by Claude Code.json`

Open `http://localhost:7860` next to the terminal — the canvas updates live
(`notify_done` pushes a refresh). Prompts to give Claude Code, and what happened:

**1. "List the flows on my LangFlow server."**
→ `list_flows` returns every flow with an ASCII graph
(`ChatInput -> CustomComponent, CustomComponent -> ChatOutput`, …).

**2. "Build a flow named 'Built by Claude Code': Chat Input → a custom Python
component that translates text to leetspeak → Chat Output."**
→ one `batch` call: `create_flow` + 3× `add_component` + `configure_component`
(writes the component's Python `code`) + 2× `connect_components` + `layout_flow`.

**3. "Run it with 'Hello Langflow agents'."**
→ `run_flow` → `H3ll0 L4ngfl0w 4g3nt5`

**4. "Improve the component: also map t and l, and append a stats line."**
→ `configure_component` with new code, `run_flow` again →

```
H3|_|_0 |_4ngf|_0w 4g3n75
---
12/21 characters translated
```

**5. "Export the flow into the lesson folder."**
→ `export_flow` (sensitive fields redacted) → `Built by Claude Code.json`.

The Text Analyzer from lesson 1 was built the same way, as a one-shot spec:

```
name: Text Analyzer
description: Counts words and characters ...

nodes:
  IN: ChatInput
  ANALYZE: CustomComponent
  OUT: ChatOutput

edges:
  IN.message -> ANALYZE.input_value
  ANALYZE.output -> OUT.input_value

config:
  ANALYZE.code: |
    <the component's Python code>
```

## Known issues (LangFlow 1.13.0 server + lfx 1.13.0)

| Issue | Workaround |
| --- | --- |
| Custom → custom connections are rejected (`output 'output' produces ['JSON'], but input accepts ['Message']`): `configure_component` stores the `code` but does not rebuild the node template, so the type checker still sees the default Custom Component signature. | One custom component per chain segment (custom → Chat Output passes), or put built-in components between them (lfx-mcp suggests a `ParserComponent`). |
| For the same reason the node keeps the default output `output` → method `build_output`. Code with another method name fails at run time: `Attribute build_output not found in <Class>`. | Name the output `output` and the method `build_output`, like the two example components. |
| For the same reason, nodes built this way still show the title "Custom Component" in the UI until the component is opened once (cosmetic — the code runs correctly). | Open the component in the canvas to refresh it. |

Fixed since 1.10.3: `create_flow_from_spec` with `validate: true` (the default)
no longer dies with sqlite `database is locked`.

## After a fresh LangFlow volume

The API key lives in the LangFlow database. A new volume means a new database,
and the old key in `.mcp.json` then gets `403` on every call. Create a new key
(command above), put it into `.mcp.json`, and restart Claude Code. The `login`
tool does not help in this setup: it takes a username and password, and
auto-login has none.
