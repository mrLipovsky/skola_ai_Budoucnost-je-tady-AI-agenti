# 0 — The gateway

One LiteLLM proxy both agents talk to. Start it once, leave it running.

The agents call `http://localhost:4200/v1` and name an **alias** — `agent` or
`planner`. No agent names a provider, a model or Unsloth's port; which local
model is looking at your screen is decided in `litellm_config.yaml` and nowhere
else. This is the same idea as
[`Version_2/9_ai_agents_practically/0_infra`](../../../Version_2/9_ai_agents_practically/0_infra/README.md),
on its own ports so the two stacks coexist.

```mermaid
flowchart LR
    subgraph A["an agent names a JOB"]
        AG["agent<br/><i>vision + tools</i>"]
        PL["planner<br/><i>vision, prose</i>"]
    end
    AG --> GW
    PL --> GW
    GW{{"LiteLLM gateway<br/>localhost:4200"}}
    GW --> US["Unsloth Studio :8888<br/><b>gemma-4-26B-A4B-it-qat</b><br/><i>local · free · thinking off</i>"]
```

There is **no cloud fallback**, on purpose: every request carries a screenshot
of your desktop. If Unsloth is down the agent fails loudly instead of quietly
sending your screen somewhere else.

## Start

Unsloth needs a real API key. Export it in the shell you start the stack from
(or put `UNSLOTH_API_KEY=` in `.env`):

```bash
export UNSLOTH_API_KEY=...      # from Unsloth Studio
cp .env.example .env
docker compose up -d
```

Then load the model in Unsloth Studio: `unsloth/gemma-4-26B-A4B-it-qat-GGUF`.
With `Settings > API > Model auto-switch` on, the first call loads it for you.

Check it:

```bash
curl -s http://localhost:4200/health/liveliness

curl -s http://localhost:4200/v1/chat/completions \
  -H "Authorization: Bearer sk-computer-use" \
  -H "Content-Type: application/json" \
  -d '{"model":"agent","messages":[{"role":"user","content":"Reply with exactly: OK"}]}'
```

Admin UI (spend, logs, keys): <http://localhost:4200/ui>, master key from `.env`.

## The aliases

| alias | job | needs | runs on |
|---|---|---|---|
| `agent` | the operator loop — sees the annotated screenshot, calls `mouse_click`, `keyboard_type`, … | vision **and** tool calling | Unsloth, `unsloth/gemma-4-26B-A4B-it-qat-GGUF` |
| `planner` | plan / replan in the Plan-Execute agent — sees the screenshot, writes a numbered list | vision | same |

Same model twice, named for the job. That is what lets you point `planner` at
a bigger model without touching a `.py` file. Both use the same model id, so
switching between them swaps nothing in Unsloth.

## Thinking is off

Unsloth turns Gemma 4's thinking **on** by default (LM Studio did not). Both
aliases switch it off with `extra_body: enable_thinking: false`. Measured on
the red-square probe (800×500 image, one `mouse_click` tool):

| thinking | result |
|---|---|
| on | looped ("is it at [730, 350, 800, 400]? No.") until `max_tokens` ran out — no tool call |
| off | a tool call in 0.4 s |

Off costs nothing here: the agent clicks the centre pixels that OmniParser
puts in the element list, not the model's own guess. `reasoning_effort` does
not reach Unsloth through the `openai/` provider, so `get_model(...,
reasoning_effort=...)` does not change this. To try thinking on, delete the
`extra_body` block of an alias and `docker compose restart litellm`.

## What you need

| | |
|---|---|
| Docker | for this stack |
| Unsloth Studio | on `:8888`, with `unsloth/gemma-4-26B-A4B-it-qat-GGUF` downloaded, and its API key |

## Ports

`4200` (gateway) and `5435` (postgres) — the practically gateway owns
`4100`/`5434`, LiteLLM's defaults `4000`/`5432` are usually taken by something
else on a dev machine.

## Troubleshooting

**`{"error":"No connected db."}`** — Postgres did not come up. `docker compose ps`.

**Every call answers 401.** The container has no Unsloth key. Export
`UNSLOTH_API_KEY` and run `docker compose up -d` again — a restart alone keeps
the old, empty value.

**One step suddenly takes 10–20 s.** Unsloth holds one active model. Something
else called another model id and unloaded the 26B; the next call loads it back.

**A prompt is refused for length.** `max_input_tokens` follows the context
Unsloth picked at load time (65536 on 2026-11-30). `GET /v1/status` on `:8888`
shows the live value.
