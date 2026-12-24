# 1 — Flow as an MCP tool (LangFlow as MCP server)

Every LangFlow **project** is an MCP server. Any flow that ends in a **Chat Output**
component can be exposed as an MCP *tool*, and any MCP client — Claude Code, Claude
Desktop, Cursor, another LangFlow — can call it like a function.

Docs: `https://docs.langflow.org/mcp-server`

## The flow

`Text Analyzer.json` — `Chat Input → Text Analyzer (custom component) → Chat Output`.
No API keys, no databases. The custom component:

```python
from langflow.custom.custom_component.component import Component
from langflow.io import MessageTextInput, Output
from langflow.schema.message import Message


class TextAnalyzerComponent(Component):
    display_name = "Text Analyzer"
    description = "Counts words and characters, returns uppercase text"
    icon = "type"
    name = "TextAnalyzerComponent"

    inputs = [
        MessageTextInput(
            name="input_value",
            display_name="Input Text",
            info="Text to analyze",
            tool_mode=True,
        ),
    ]

    outputs = [
        Output(display_name="Analysis", name="output", method="build_output"),
    ]

    def build_output(self) -> Message:
        text = self.input_value or ""
        words = text.split()
        longest = max(words, key=len) if words else "-"
        report = (
            "TEXT ANALYSIS\n"
            f"- characters: {len(text)}\n"
            f"- words: {len(words)}\n"
            f"- longest word: {longest}\n"
            f"- uppercase: {text.upper()}"
        )
        self.status = f"Analyzed {len(words)} words"
        return Message(text=report)
```

> Fun fact: this flow was not clicked together in the UI — Claude Code built it with a
> single `create_flow_from_spec` call. That is the next lesson
> (`../2-claude-code-builds-flows`).

## Expose the flow as a tool

Import `Text Analyzer.json`, then either use the UI — project page → **MCP Server**
tab → *Edit Tools* → enable the flow and set the tool name — or do the same via the
API (this is all the UI does):

```bash
PROJECT_ID=$(curl -s http://localhost:7860/api/v1/projects/ \
  | python3 -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")

FLOW_ID=<id of the imported flow>

curl -X PATCH "http://localhost:7860/api/v1/mcp/project/$PROJECT_ID" \
  -H "Content-Type: application/json" \
  -d '{"settings":[{"id":"'$FLOW_ID'","mcp_enabled":true,
       "action_name":"analyze_text",
       "action_description":"Analyze a text: count words and characters, find the longest word, and return an uppercase version."}]}'
```

The MCP server itself is always on (`LANGFLOW_MCP_SERVER_ENABLED` defaults to
`true`) — only the per-flow exposure is off by default.

## Connect Claude Code

The project's MCP endpoint (streamable HTTP, no proxy needed):

```
http://localhost:7860/api/v1/mcp/project/<PROJECT_ID>/streamable
```

This repo already registers it in the root `.mcp.json`:

```json
"langflow": {
  "type": "http",
  "url": "http://localhost:7860/api/v1/mcp/project/caf55569-f638-41c2-bfcf-02f032e91506/streamable"
}
```

Outside this repo:

```bash
claude mcp add --transport http langflow \
  "http://localhost:7860/api/v1/mcp/project/$PROJECT_ID/streamable"
```

> The project ID lives in the LangFlow database inside the `my_langflow_data`
> volume. If you delete the volume (or run without
> `LANGFLOW_SAVE_DB_IN_CONFIG_DIR=true`, which keeps the database outside the
> volume), the ID changes — update the URL and enable the tool again.

## Demo

Ask Claude Code:

> Use the `analyze_text` tool on the sentence "LangFlow exposes every flow as an MCP tool"

Claude Code calls the tool, LangFlow runs the flow, and the answer comes back:

```
TEXT ANALYSIS
- characters: 42
- words: 8
- longest word: LangFlow
- uppercase: LANGFLOW EXPOSES EVERY FLOW AS AN MCP TOOL
```

## Notes

| Note | Detail |
| --- | --- |
| Tool schema | Chat-input flows always get one `input_value` string argument (plus an optional `session_id`). Write the `action_description` for the *calling agent*, not for humans. |
| Auth | None here (`LANGFLOW_SKIP_AUTH_AUTO_LOGIN=true`). On a secured instance add `"headers": {"x-api-key": "..."}` to the `.mcp.json` entry. |
| Other clients | Claude Desktop and other stdio-only clients need `uvx mcp-proxy --transport streamablehttp <URL>` in front of the same endpoint. |
