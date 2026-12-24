# Deep Agents (deepagents)

[deepagents](https://github.com/langchain-ai/deepagents) is an opinionated,
batteries-included agent harness built on top of LangGraph / LangChain 1.x.
It bundles the ingredients that make an agent good at **long-horizon,
multi-step work** (the same recipe as Claude Code):

| Ingredient | What you get |
| --- | --- |
| Planning | a `write_todos` tool — the agent maintains its own todo list. Opt-in since 0.7: add `TodoListMiddleware` |
| Filesystem | `ls / read_file / write_file / edit_file / delete / glob / grep` over pluggable backends |
| Shell | an `execute` tool — it runs commands only when the backend is a sandbox |
| Sub-agents | a `task` tool that spawns sub-agents with **isolated context windows** |
| Skills | Anthropic's Agent Skills pattern (`SKILL.md` files, progressive disclosure) |
| Context management | summarization + offloading of large tool results to files |
| Human-in-the-loop | pause/approve/reject tool calls via LangGraph interrupts |

Everything is created through a single entry point, `create_deep_agent(...)`,
which returns a regular LangGraph `CompiledStateGraph` (so `invoke`, `stream`,
`ainvoke`, checkpointers, … all work as usual).

## Setup — the AI gateway

No lesson here talks to an engine. Every lesson asks the **AI gateway** —
LiteLLM from the [`ai-gateway`](https://github.com/lukaskellerstein/ai-gateway)
repo (`litellm/`, `http://localhost:24000`) — for an **alias**, and the gateway
decides who answers. The default alias is `unsloth-gemma4-26b`, which runs
**100% locally and free** on your own machine.

Tested with `deepagents 0.7.34`, `langchain 1.4.9` and `langgraph 1.2.20`
(November 2026).

Start two things:

1. **Unsloth Studio** (port 8888) with `unsloth/gemma-4-26B-A4B-it-qat-GGUF`
   loaded. Unsloth needs a real key: create one in *Settings → API → API keys*
   and export it in your shell as `UNSLOTH_API_KEY`.
2. **The gateway**, from the same shell:

   ```bash
   cd ai-gateway/litellm
   podman compose up -d
   ```

Then `uv run main.py` in any lesson folder. `model.py` defaults to the
gateway's URL and master key, so a lesson needs no `.env`. Set
`LITELLM_BASE_URL` and `LITELLM_API_KEY` to point it somewhere else.

### Swapping the model

One line in `model.py` (or the `DEEPAGENTS_MODEL` environment variable) changes
every lesson at once. Any alias of the gateway works:

| Alias | Engine | Cost |
| --- | --- | --- |
| **`unsloth-gemma4-26b`** ✅ | Unsloth Studio, your machine — thinks before it answers | free |
| `unsloth-gemma4-26b-fast` | the same loaded weights with thinking off — faster | free |
| `lms-gemma4-26b` | LM Studio — the same weights, other engine. It loads a second copy (15.6 GB) | free |
| `unsloth-gemma4-e4b` | Unsloth, 4B — faster but weaker | free |
| `openai-gpt6-luna` | cloud | paid |

### Why the 26B and not the 4B?

Gemma 4 26B-A4B is a **MoE** model: 26B parameters in total, only 4B active per
token. So it is about as fast as a 4B model but calls tools like a large one.
That matters here — a deep agent hands the model 10+ tools at once, and the 4B
aliases lose the plot in that prompt.

### Why the gateway states `max_tokens` and `timeout`

LiteLLM ships a price and context table for every cloud model, and knows
**nothing** about a model on your machine. So each local alias declares its own
limits, and the lessons inherit them:

- `max_tokens: 8192` — on Unsloth the 26B **thinks before it answers**, and
  the thinking spends the same budget as the reply. Too small and `content`
  comes back empty, `finish_reason: "length"`, no error.
- `timeout: 3600` — a local GPU reads a big agent prompt for minutes before the
  first token. LiteLLM's default 600 s expires mid-prompt and reports a 400 it
  never retries.

See [`litellm/config/unsloth.yaml`](https://github.com/lukaskellerstein/ai-gateway/blob/main/litellm/config/unsloth.yaml)
in the gateway repo for the whole story.

### Local-model tips

- deepagents raises the LangGraph `recursion_limit` to **9999** — sized for
  frontier models. If a small local model gets confused it can loop for an
  hour. All lessons therefore pass `config={"recursion_limit": 50}` so a bad
  run fails fast, and the multi-step lessons **stream** so you can watch what
  the agent is doing.
- If a lesson seems stuck, look at the gateway log (`podman compose logs -f
  litellm` in `ai-gateway/litellm`) and at Unsloth Studio's own server log.
- deepagents 0.7 adds two middleware hooks that show up as steps with no
  messages (`PatchToolCallsMiddleware.before_agent`,
  `_ParentNotifierMiddleware.after_agent`). The streaming lessons skip them.

## Lessons

| Lesson | Topic |
| --- | --- |
| `01_basics` | Minimal deep agent — built-in planning (`write_todos`) + virtual filesystem |
| `02_custom_tools` | Adding your own `@tool` functions next to the built-ins |
| `03_mcp` | MCP tools via `langchain.mcp` (`MCPAdapter`) + a local stdio MCP server |
| `04_backends` | Where files live: state / filesystem / store / composite — and how two agents hand over a scratchpad or a memory |
| `05_skills` | Agent Skills — `SKILL.md` files with progressive disclosure |
| `06_human_in_loop` | Interrupts: approve / reject tool calls before they run |
| `07_subagents` | Declarative `SubAgent`s and the `task` tool (context isolation) — each sub-agent can have its own skills, middleware, interrupts and file permissions |

The four long jobs in [`50_practical`](50_practical/) put all of these
together.

Sub-agents come late on purpose: a sub-agent can carry everything from
lessons 4–6 (its own backend rules, skills and interrupts), so those come
first.
