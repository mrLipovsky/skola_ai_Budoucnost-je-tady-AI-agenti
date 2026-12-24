# 4 — ReAct computer-use agent

Observe → act → verify, in a loop, until the result is on the screen. LangGraph
for the loop, MCP 2026-07-28 for the hands, OmniParser for the eyes, a local
model behind the gateway for the brain.

```mermaid
flowchart LR
    A["analyze<br/><i>screenshot → OmniParser</i>"] --> B["agent<br/><i>one tool call, or stop</i>"]
    B -->|tool call| C["tools<br/><i>MCP call → ToolMessage</i>"]
    C --> A
    B -->|"no tool call"| E([END])
```

`analyze` runs before **every** agent turn — the model never has to remember to
look, and can never act on a stale screen.

## Run

Start, in this order (each in its own terminal / machine):

1. `../0_infra` — `docker compose up -d`, then `lms load google/gemma-4-26b-a4b --gpu max`
2. `../2_mcp_cu_server` — **inside the VM**: `uv run python server.py` (try `--dry-run` first)
3. `../3_server_omniparser` — `uv run server.py` (recommended; without it the model
   gets the raw screenshot and no element list)
4. this agent:

```bash
uv sync
cp .env.example .env         # only if something is not on its default port
uv run main.py --task "Open Notepad and write 'Hello world'. Save it as C:\Users\Lukas\Documents\aaa.txt." --max-iterations 40
uv run main.py               # interactive
```

What a run looks like — this is a real one, against a `--dry-run` server on
the macOS host with OmniParser on the Apple GPU (so nothing actually happens
on the desktop, and the server's `instructions` say macOS, hence Spotlight
instead of Win+R):

```
🔧 14 tools from http://127.0.0.1:8077/mcp (protocol 2026-07-28): ['get_screen_size', 'mouse_position', 'locate_image', 'keyboard_hotkey', 'keyboard_type', 'keyboard_press', 'keyboard_hold', 'keyboard_release', 'mouse_click', 'mouse_double_click', 'mouse_right_click', 'mouse_move', 'mouse_scroll', 'mouse_drag']

📸 analyze: screenshot + OmniParser
   102 UI elements · screen 2056x1329

🤖 agent: turn 1/3
   🔧 keyboard_hotkey({'keys': ['command', 'space']})

⚙️  keyboard_hotkey({'keys': ['command', 'space']})
   ↳ {"action": "keyboard_hotkey", "detail": "command+space"}

📸 analyze: screenshot + OmniParser
   203 UI elements · screen 2056x1329

🤖 agent: turn 2/3
   🔧 keyboard_type({'text': 'Calculator'})

⚙️  keyboard_type({'text': 'Calculator'})
   ↳ {"action": "keyboard_type", "detail": "typed 10 characters"}

📸 analyze: screenshot + OmniParser
   203 UI elements · screen 2056x1329

🤖 agent: turn 3/3
   🔧 keyboard_press({'key': 'enter', 'presses': 1})

⏰ reached max iterations (3)
🏁 done. (no final message)
📁 logs: agent_logs_react/20260817_180432
```

On the real VM the screen changes after each action and the loop ends with a
one-line summary instead of the iteration cap. Each step costs ~5.3k prompt
tokens (the element list plus an 800-px image) and a few seconds on the local
model.

Every step is logged under `agent_logs_react/<session>/steps/step_NNNN/` with
the screenshot, the annotated screenshot, the parsed elements and the exact
LLM request/response — open `session_report.md` first.

## Example tasks (Windows VM)

```bash
uv run main.py --task "Open Windows Calculator and calculate 1234 * 5678." --max-iterations 25
uv run main.py --task "Navigate to the Downloads folder and create a new folder named 'my_projects'." --max-iterations 40
uv run main.py --task "Open Notepad and Calculator side by side. In Notepad type '15 + 28 = ', compute it in Calculator and type the answer in Notepad." --max-iterations 40
uv run main.py --task "Open the default browser, go to google.com and search for 'current weather'." --max-iterations 40
uv run main.py --task "Open Paint, draw a simple shape, then switch to Notepad and describe what you drew." --max-iterations 30
```

## What changed since Version_2

| | Version_2 | here |
|---|---|---|
| MCP client | `streamablehttp_client` + `ClientSession` + `initialize()`, a new session **per call** | `MCPAdapter(url)` from `langchain.mcp`; `server/discover` once, then plain requests |
| Tool wrapping | 200 lines rebuilding Pydantic models from JSON schema | `await mcp.list_tools()`, the server's `inputSchema` as-is |
| Tool results | JSON text parsed out of a content block | a `ToolMessage`: the server's JSON as text, `structured_content` in `artifact`; a failed action is `status="error"` with the server's reason |
| Screenshot | base64 inside a JSON string | an MCP `ImageContent` block |
| Model | `ChatOpenAI(model="gpt-4.1")` in the node file | `get_model("agent")` → gateway alias → local Gemma 4 |
| OS knowledge | Windows shortcuts hard-coded in the system prompt | arrives as MCP `instructions` from the server |
| Graph | sync nodes wrapping `asyncio.run` | async nodes, `graph.astream` |
| Parser down | model got no image at all | model gets the raw screenshot |

## What to read in the code

**`main.py` + `graph.py`** — the whole MCP side is a few lines.
`MCPAdapter(url)` connects, `await mcp.list_tools()` gives LangChain tools
whose `args_schema` is the server's `inputSchema` verbatim, and `graph.py`
drops `take_screenshot` from the model's list. There is no session under
2026-07-28; `async with` is held for the run only to reuse the connection.

**`nodes/tool_node.py`** — it passes the whole tool call to the tool
(`tool.ainvoke(call)`), so it gets back a finished `ToolMessage`. A failed
action (the server's `isError`, for example a click off-screen) comes back
with `status="error"` and the server's reason, and the model reads it.

**`utils/screen_analyzer.py`** — the harness's own MCP calls
(`take_screenshot`, `get_screen_size`, `mouse_position`) go through
`mcp.client`, the FastMCP client under the adapter. Then coordinates. OmniParser boxes are normalised
to the image; the mouse wants screen pixels. The server scales HiDPI captures
so image pixels *are* mouse coordinates, and the element list is built against
`get_screen_size`, so `[12] icon - 'File' @ (34, 61)` can go straight into
`mouse_click(x=34, y=61)`.

**`nodes/agent_node.py`** — the screen is sent as the *last message of the
current request only*, not appended to state. The history holds the model's
turns and tool results; it never accumulates screenshots, so a 40-step run
does not carry 40 images.

**`nodes/agent_node.py`, `SYSTEM_PROMPT`** — the pattern (observe / act /
verify / stop) is here; the desktop (Win+R vs Cmd+Space, key names) is
`{instructions}` from the server. Point this same agent at a Mac and it uses
Spotlight — verified: run against a `--dry-run` server on macOS it opened its
turn with `keyboard_hotkey(['command', 'space'])`.

**`graph.py`** — `take_screenshot` is excluded from the model's tools. The
harness takes the screenshot; the model should spend its turns acting.

## Tuning

- `--max-iterations` is the only knob most tasks need. Multi-app tasks want 40+.
- `get_model("agent", reasoning_effort="none")` in `main.py` turns Gemma 4's
  thinking off: faster turns, slightly coarser grounding. See `../0_infra`.
- Set `MODEL_IMAGE_MAX_WIDTH` in `utils/screen_analyzer.py` higher if the model
  misreads small numbered boxes on a dense screen.
