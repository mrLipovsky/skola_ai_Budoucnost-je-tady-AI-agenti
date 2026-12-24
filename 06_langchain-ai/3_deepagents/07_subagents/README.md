# 7 — Sub-agents

Sub-agents are the deep-agent answer to **context-window pollution**: instead
of one agent doing everything in one ever-growing conversation, the
orchestrator delegates isolated tasks through the built-in `task` tool.

- A declarative sub-agent is just a dict: `name`, `description`,
  `system_prompt`, optional `tools` and `model` (omitted = inherit parent's),
  and more - see [all the keys](#all-the-keys-of-a-sub-agent) below.
- Each `task(...)` call runs the sub-agent in a **fresh context window**; the
  orchestrator receives only the final answer — none of the sub-agent's
  intermediate tool calls or token usage leaks into the main conversation.
- deepagents also auto-adds a `general-purpose` sub-agent by default.

Here an orchestrator delegates to a `researcher` (with a knowledge-base tool)
and a `writer` (no tools), then saves the result itself.

## All the keys of a sub-agent

`main.py` runs with the first five keys. The others are in the file,
commented out - uncomment one to try it. They reuse what the lessons before
taught: `04_backends`, `05_skills` and `06_human_in_loop`.

| Key | Omitted = | In `main.py` |
| --- | --- | --- |
| `name`, `description` | required | both sub-agents |
| `system_prompt` | empty prompt | both sub-agents |
| `tools` | the main agent's tools | researcher |
| `model` | the main agent's model | commented |
| `middleware` | default stack only | researcher: max 3 searches |
| `interrupt_on` | the main agent's `interrupt_on` | researcher: approve each search |
| `permissions` | the main agent's rules | researcher: read files, never write |
| `skills` | **no skills** | writer: `./skills/article-writing/` |
| `response_format` | last message as text | - |
| `mode` | `"isolated"` (`"fork"` = sees the parent's chat, experimental) | - |

Things to know:

- A custom sub-agent does **not** get the main agent's `skills=...`. Only the
  built-in `general-purpose` sub-agent does. Give each sub-agent its own list.
- `interrupt_on` on a sub-agent pauses the **whole** run: the parent's stream
  gets the `__interrupt__`. It needs a checkpointer and a `thread_id`;
  `06_human_in_loop` shows how to resume.
- There is no `color` key (Claude Code has one). Nothing in deepagents would
  show it - color your own printout by `subagent_type` instead.
- The dicts are not checked at runtime: an unknown key or a typo is silently
  ignored. Annotate them (`researcher: SubAgent = {...}`,
  `from deepagents import SubAgent`) and the IDE flags it.

Local-model tip: deepagents raises the LangGraph `recursion_limit` to 9999.
A small model that gets confused can therefore loop for a very long time —
always pass a sane cap (`config={"recursion_limit": 50}`) and stream the
steps so you can watch what it is doing.

## Run

```bash
uv run main.py
```
