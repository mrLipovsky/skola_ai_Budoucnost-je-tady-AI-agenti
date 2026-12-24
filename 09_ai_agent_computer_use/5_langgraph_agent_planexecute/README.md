# 5 — Plan-Execute computer-use agent

Plan once, execute one step at a time, then look at the screen and decide:
done, or replan. Two jobs on the gateway — `planner` writes and judges,
`agent` operates — and the same MCP server and OmniParser as the ReAct agent.

```mermaid
flowchart LR
    P["plan<br/><i>planner · numbered list</i>"] --> X
    subgraph X["execute — ONE plan step"]
        direction LR
        A["execute_agent<br/><i>agent · one tool call</i>"] -->|tool call| T["execute_tools"] --> A
    end
    X --> R["replan<br/><i>planner · judges the SCREEN</i>"]
    R -->|CONTINUE, new plan| X
    R -->|COMPLETE| E([END])
```

## Run

Same prerequisites as [`../4_langgraph_agent_react`](../4_langgraph_agent_react/README.md):
gateway (`../0_infra`), MCP server inside the VM (`../2_mcp_cu_server`),
OmniParser (`../3_server_omniparser`).

```bash
uv sync
uv run main.py --task "Open Notepad and write 'Hello world'. Save it as C:\Users\Lukas\Documents\aaa.txt. Verify the file was created." \
    --max-replans 15 --max-execution-iterations 5
```

A real run against a `--dry-run` server on the macOS host (nothing changes on
the desktop, so the replanner keeps saying CONTINUE — which is exactly the
behaviour worth seeing):

```
📋 PLAN   (cycle 1, node step 1)
   👀 136 UI elements · cursor (213, -293) · screen 2056x1329
📝 plan (4 steps):
   1. Press Cmd+Space to open Spotlight.
   2. Type "Calculator" and press Enter.
   3. Type "12*7" and press Enter.
   4. Verify that the result is 84.

🚀 EXECUTE   (cycle 1, node step 2)
   ── step 1/4 · attempt 1/2: Press Cmd+Space to open Spotlight.
   🔧 keyboard_hotkey({'keys': ['command', 'space']})
   ⚙️  keyboard_hotkey({'keys': ['command', 'space']})
      ↳ {"action": "keyboard_hotkey", "detail": "command+space"}
   ── step 1/4 · attempt 2/2: Press Cmd+Space to open Spotlight.
   💬 DONE: Press Cmd+Space to open Spotlight.
   ✔ step 1 attempted in 2 turn(s) · 1/4 steps

🔄 REPLAN   (cycle 1, node step 3, replans so far 0/1)
   👀 136 UI elements · cursor (-513, -866) · screen 2056x1329
   decision: CONTINUE — The Spotlight search bar is not visible on the screen, so I need to open it first.
   📝 new plan (4 steps):
      1. Press 'command' + 'space' to open Spotlight.
      2. Type "Calculator" and press 'enter'.
      3. Type "12*7" into the calculator application.
      4. Verify that the result is 84.
...
🏁 NOT completed · 2 plan/execute/replan cycle(s) · 5 node steps
```

Note the operator's `DONE` after a hotkey that (in dry-run) did nothing, and
the replanner overruling it from the screen. On the real VM Spotlight/Run
actually opens and the plan advances.

| flag | meaning | default |
|---|---|---|
| `--max-replans` | replan rounds. **The replanner runs after every step**, so this is roughly the number of steps you allow | 10 |
| `--max-execution-iterations` | ReAct attempts per plan step | 10 |
| `--log-dir`, `--session-id` | where the hierarchical log goes | `agent_logs_planexecute/<timestamp>` |

## How it is put together

**`nodes/plan_node.py`** — one `planner` call: task + current screen → numbered
list. `parse_plan()` keeps only lines that look like `1. …` / `- …`.

**`nodes/execute_node.py`** — a LangGraph *subgraph* over the same state:
`execute_agent ⇄ execute_tools`, the ReAct loop of lesson 4 scoped to a single
instruction. It is compiled once and invoked per plan step with a fresh
`messages` list, so each step starts with a clean context. The operator ends a
step by answering `DONE: …` or `FAILED: …` with no tool call.

**`nodes/replan_node.py`** — the replanner does **not** read the execution
transcript. It reads the screen and the ticked plan, and answers
`DECISION / REASON / PLAN`. That is the whole reason this pattern exists: the
operator will happily say `DONE` after a hotkey that did nothing (we watched it
do exactly that against a `--dry-run` server), and the replanner catches it
because the screen has not changed.

**`nodes/common.py`** — `look()` (screenshot + OmniParser + cursor, logged),
`screen_message()` (the one multimodal message every node appends last),
`parse_plan()`.

**Two aliases.** `main.py` builds the graph with `get_model("agent")` for the
operator and `get_model("planner")` for plan/replan. Today both resolve to
`google/gemma-4-26b-a4b`; making the planner a bigger model — or Muse, which
plans fine and operates coarsely — is one line in `../0_infra/litellm_config.yaml`.

## What changed since Version_2

Everything listed in the [ReAct README](../4_langgraph_agent_react/README.md#what-changed-since-version_2), plus:

| | Version_2 | here |
|---|---|---|
| `mouse_position` | called a tool the server did not have, then fell back to importing **pyautogui in the agent** and finally to a hand-rolled cursor tracker | the server has the tool; `utils/cursor_tracker.py` and the `pyautogui` dependency are gone |
| Tools | `get_computer_tools()` re-listed the MCP tools **on every plan step** (a new session each time) | listed once at startup |
| Execute subgraph | rebuilt on every plan step | compiled once |
| Message trimming | 50 lines reconstructing complete AI/Tool pairs from the shared history | each step runs on its own fresh history |
| Prompts | Windows shortcuts in three prompts | `{instructions}` from the MCP server, once, in each |

## Logs

`agent_logs_planexecute/<session>/` mirrors the loop:

```
big_cycle_01/
  node_step_001_1_plan/       screenshot, annotated screenshot, elements, LLM request/response
  node_step_002_2_execute/
    small_cycle_01/           one ReAct turn: screen + LLM request/response + tool result
    small_cycle_02/
  node_step_003_3_replan/
big_cycle_02/ ...
session_report.md
```
