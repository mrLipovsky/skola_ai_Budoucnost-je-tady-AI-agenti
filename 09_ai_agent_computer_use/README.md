# 9 — Computer use: an agent that drives a desktop

An agent that sees a screen, decides, and moves the mouse and types — built
from parts you have met in earlier lessons: **MCP 2026-07-28** for the hands
(lesson 2), a **local model** through a LiteLLM gateway for the brain (lesson
9 / practically), OmniParser for the eyes, LangGraph for the loop.

This is `Version_2/9_ai_agent_computer_use` migrated: the MCP server rewritten
for the stateless protocol on `mcp==2.0.0`, the agents moved from `gpt-4.1` to
Gemma 4 (or Muse) in LM Studio, and the plumbing brought up to the conventions
of the rest of `Version_3`.

```mermaid
flowchart LR
    subgraph VM["Windows VM  (1_vm)"]
        MCP["2_mcp_cu_server<br/><i>MCP 2026-07-28 · :8000</i>"]
        DESK["the desktop<br/><i>keyboard · mouse · screen</i>"]
        MCP --- DESK
    end
    subgraph HOST["host machine"]
        AG["4 · ReAct agent<br/>5 · Plan-Execute agent<br/><i>LangGraph</i>"]
        OMNI["3_server_omniparser<br/><i>:8500</i>"]
        GW["0_infra · LiteLLM<br/><i>:4200 · alias agent / planner</i>"]
        LMS["LM Studio<br/><i>gemma-4-26b-a4b · :1234</i>"]
    end
    AG -->|"tools/call · one POST each"| MCP
    AG -->|"screenshot → elements"| OMNI
    AG -->|"chat completions + image"| GW --> LMS
```

## The pieces

| # | folder | runs where | what |
|---|---|---|---|
| 0 | [`0_infra`](0_infra/) | host, Docker | LiteLLM gateway on `:4200`. Aliases `agent` (vision + tools) and `planner` (vision). Local only, **no cloud fallback** — every request carries a screenshot of your desktop |
| 1 | [`1_vm`](1_vm/INSTALLATION_STEPS.md) | — | how to set up the Windows 11 VM (x64 or Arm64 for Apple Silicon), share the project into it, forward port 8000 |
| 2 | [`2_mcp_cu_server`](2_mcp_cu_server/) | **inside the VM** | the desktop as MCP tools. `MCPServer`, structured results, `Image` screenshots, `instructions` with the OS's shortcuts, `ttlMs` on `tools/list`, `--dry-run` |
| 3 | [`3_server_omniparser`](3_server_omniparser/) | host (GPU) | OmniParser v2 behind FastAPI: screenshot in, numbered UI elements out. Now runs on Apple Silicon's GPU too (`cuda → mps → cpu`) |
| 4 | [`4_langgraph_agent_react`](4_langgraph_agent_react/) | host | observe → act → verify, one tool call per turn |
| 5 | [`5_langgraph_agent_planexecute`](5_langgraph_agent_planexecute/) | host | plan → execute one step (a ReAct subgraph) → replan from the screen |

## Start everything

```bash
# host: the gateway + the model
cd 0_infra && cp .env.example .env && docker compose up -d
lms load google/gemma-4-26b-a4b --gpu max

# host: the eyes
cd 3_server_omniparser && uv sync && uv run server.py

# VM: the hands (see 1_vm for the port-forward)
cd 2_mcp_cu_server && uv sync && uv run python server.py --dry-run   # then without --dry-run

# host: an agent
cd 4_langgraph_agent_react && uv sync
uv run main.py --task "Open Notepad and write 'Hello world'." --max-iterations 30
```

Every folder is a self-contained `uv` project with its own README and a
working default for every URL, so with the ports above nothing needs a `.env`.

## What is new here versus Version_2

**The MCP server speaks 2026-07-28.** No `initialize`, no `Mcp-Session-Id`, no
`StreamableHTTPSessionManager` boilerplate: `mcp.server.MCPServer`, type hints
as schemas, Pydantic results as `structuredContent`, the screenshot as an MCP
`Image` block. Read [`2_mcp_cu_server/README.md`](2_mcp_cu_server/README.md#what-is-2026-07-28-about-it)
for the list, and [`../2_MCP/8_MIGRATION`](../2_MCP/8_MIGRATION/README.md) for
why each of those changed.

**There is deliberately no handle.** Chapter 7 of the MCP lesson mints
`browser_id` handles because one server holds many browsers. This server holds
exactly one desktop, so every call stands alone and the *screen* is the state —
you read it with a screenshot. Knowing when the handle pattern is *not* needed
is part of learning it.

**The agents use `langchain.mcp`.** `MCPAdapter(url)` does one
`server/discover`, then plain requests, and `await mcp.list_tools()` turns
every server tool into a LangChain tool with the server's `inputSchema` as-is.
The Version_2 agents opened a new session and ran the handshake for *every*
tool call. The three calls the harness makes itself (screenshot, screen size,
cursor) go through the FastMCP client under the adapter, `mcp.client`.
`langchain.mcp` is in beta; it replaces `langchain-mcp-adapters`, which never
worked with mcp 2.x.

**The model is local, and picked by job.** `get_model("agent")` /
`get_model("planner")` name aliases on the gateway; `0_infra/litellm_config.yaml`
maps them to `google/gemma-4-26b-a4b` in LM Studio. Swapping in
`meta/muse-glimmer` is one line there. What we measured about the two is in
[`0_infra/README.md`](0_infra/README.md#gemma-4-or-muse).

**OS knowledge moved to the server.** The Version_2 prompts hard-coded Windows
shortcuts. Now the server puts `Win+R …` or `Cmd+Space …` into its MCP
`instructions`, and the agents append that to their system prompt. Pointed at
a `--dry-run` server on macOS, the unchanged ReAct agent opened with
`keyboard_hotkey(['command', 'space'])`.

**Coordinates are right on HiDPI.** OmniParser boxes are normalised to the
image; the mouse wants screen pixels. The server scales captures to the mouse
coordinate space (a Retina Mac captures 4112×2658 for a 2056×1329 screen), and
the agents build the element list against `get_screen_size`.

**`mouse_position` exists, and `keyboard_press` taps.** The Version_2
Plan-Execute agent called `mouse_position`, got "tool not found", imported
`pyautogui` *into the agent* as a fallback, and finally fell back to a
hand-rolled cursor tracker. All of that is gone. And Version_2's
`keyboard_press` meant press-and-*hold* — the local model called it for
Enter, meaning a tap, in the very first test run. Names are part of the API
the model reads: `keyboard_press` now taps, `keyboard_hold` holds.

**OmniParser runs on the Mac's GPU.** Version_2 chose `cuda` or `cpu`; on
Apple Silicon that meant CPU and 27–41 s per screenshot. It now picks
`cuda → mps → cpu`: same screenshot, 2.8 s.

## Two things worth knowing before you run it

**Thinking on or off.** Gemma 4 reasons before it answers. On a click-the-red-
square probe through the gateway, thinking on hit the pixel-exact centre in 2
of 3 runs and once spent a 300-token budget without answering; thinking off
always answered, always inside the square, never dead centre. The agents leave
thinking on with the gateway's 4096-token default. `get_model(...,
reasoning_effort="none")` turns it off; the config passes the flag through.

**The operator will claim success.** Against a `--dry-run` server, where no
key press does anything, the execute agent still answered `DONE: Press
Cmd+Space to open Spotlight` after one attempt. The Plan-Execute replanner
caught it (`CONTINUE — the Calculator app is not open`) because it judges the
screen, not the transcript. That is why the pattern is here, and why the ReAct
prompt says *verify* three times.

## What was and was not tested while migrating

Tested on this machine (macOS host, LM Studio, the gateway in Docker):

- `2_mcp_cu_server` over real HTTP: discover, `tools/list` with its cache hint,
  `desktop://info`, all read-only tools, a legible off-screen error, `--dry-run`
  actions, one POST per call with a shared cache store.
- Vision + tool calling through the gateway to Gemma 4; `reasoning_effort`
  pass-through; Muse Glimmer's behaviour on the same probe.
- OmniParser on the Mac: installed, weights downloaded, and moved from CPU to
  the Apple GPU (MPS) — same screenshot 26.8 s → 2.8 s; details in its README.
- Both agents end-to-end against the dry-run server, with and without
  OmniParser (137 elements parsed; and graceful degradation to the raw
  screenshot when the parser is down).

Not run here: the Windows VM path — the MCP server was exercised on the macOS
host, where the same code reports `platform: Darwin` and macOS shortcuts.
