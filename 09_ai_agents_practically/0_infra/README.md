# 0 — The gateway

One LiteLLM proxy that all five lessons talk to. Start it once, leave it running.

Lessons call `http://localhost:4100/v1` and name an **alias**. No lesson names a
provider or a model. That is the point: swapping the model behind `agent` is one
line in `litellm_config.yaml` and zero lines of Python.

```mermaid
flowchart LR
    subgraph L["a lesson names a JOB"]
        AG["agent"]
        CH["chat"]
        JU["judge"]
        EM["embed"]
    end

    AG --> GW
    CH --> GW
    JU --> GW
    EM --> GW

    GW{{"LiteLLM gateway<br/>localhost:4100"}}

    GW -->|"agent · chat"| LM["Unsloth Studio<br/><b>gemma-4-26B-A4B-it-qat</b><br/><i>local · free · thinking off</i>"]
    GW -->|embed| NE["LM Studio<br/>nomic-embed 768d<br/><i>no fallback</i>"]
    GW -->|judge| FR
    LM -.->|on error| FR["OpenRouter<br/>gemma-4-26b-a4b-it:free"]
    FR -.->|on error| PD["OpenRouter<br/>same model, paid"]

    style NE stroke-dasharray: 4 4
```

The dotted edges are the fallback chain, and they are like-for-like: the same
weights, somewhere else. `judge` skips local entirely and `embed` has no
fallback at all — both for reasons spelled out below.

## Start

Unsloth needs a real API key. Export it in the shell you start the stack from
(or put `UNSLOTH_API_KEY=` in `.env`):

```bash
export UNSLOTH_API_KEY=...  # from Unsloth Studio
cp .env.example .env        # then put your OpenRouter key in it
docker compose up -d
```

Then load the local model in Unsloth Studio — the default path for every
lesson: `unsloth/gemma-4-26B-A4B-it-qat-GGUF`. With `Settings > API > Model
auto-switch` on, the first call loads it for you.

Lesson 1 also needs LM Studio running, for `embed` only (it loads the small
embedder on the first call).

Check it:

```bash
curl -s http://localhost:4100/health/liveliness

curl -s http://localhost:4100/v1/chat/completions \
  -H "Authorization: Bearer sk-agents-practically" \
  -H "Content-Type: application/json" \
  -d '{"model":"chat","messages":[{"role":"user","content":"Reply with exactly: OK"}]}'
```

Admin UI (spend, logs, keys): <http://localhost:4100/ui>, master key from `.env`.

## The aliases

| alias   | job                             | runs on                             |
| ------- | ------------------------------- | ----------------------------------- |
| `agent` | agent loops, tool calling       | **local** → OpenRouter free → paid  |
| `chat`  | plain LLM calls                 | **local** → OpenRouter free → paid  |
| `judge` | LLM-as-judge (lesson 5)         | OpenRouter free → paid              |
| `embed` | RAG embeddings (lesson 1)       | **local only**                      |

Local is `unsloth/gemma-4-26B-A4B-it-qat-GGUF` in Unsloth Studio, with
thinking switched off. The cloud fallback is `google/gemma-4-26b-a4b-it` on
OpenRouter — **the same model**. That
like-for-like property is why this model was picked over the `gemma-4-e4b` used
earlier in the course: e4b has no OpenRouter twin, so a fallback would silently
change which model answered your lesson.

Two aliases break the local-first pattern on purpose, and `litellm_config.yaml`
explains both at length:

- **`judge` is never local.** The Q4 quantisation degenerates into a repetition
  loop while emitting a judge's JSON verdict. The agent being graded still runs
  locally; only the grading moved.
- **`embed` has no fallback.** Lesson 1's committed Qdrant index is nomic's
  768-dim vector space. A substitute model would not error, it would return
  meaningless neighbours. So lesson 1 needs LM Studio; lessons 2–5 do not.
  It stays on LM Studio and not Unsloth because Unsloth holds one active
  model: an embed call there would unload the 26B on every RAG turn.

## What you need

| | |
|---|---|
| Docker | for this stack |
| Unsloth Studio | on `:8888`, with `unsloth/gemma-4-26B-A4B-it-qat-GGUF` downloaded, and its API key |
| LM Studio | with `text-embedding-nomic-embed-text-v1.5` (lesson 1 only) |
| OpenRouter key | free tier is enough; only lesson 5 strictly needs it |

Without Unsloth, lessons 2–5 still run — every request falls through to
OpenRouter. Without an OpenRouter key, lessons 1–4 still run as long as
Unsloth is up. Lesson 5's eval harness needs the key either way.

## Ports

`4100` (gateway) and `5434` (postgres) are deliberately not LiteLLM's usual
`4000`/`5432` — those are routinely already taken by other stacks on a dev
machine, and a port clash here looks like a broken lesson.

## Troubleshooting

**Agent does nothing and exits cleanly.** Almost always the free-tier provider
pin got removed. See the long warning above `agent-cloud` in the config: some
OpenRouter upstreams return the model's raw `<|tool_call>…` as message *text*
under an agent-scale request, so the agent sees no tool calls and stops.

**Every answer is slow and the spend log shows OpenRouter.** The local call
failed and the fallback took over. Most often the container has no Unsloth
key: export `UNSLOTH_API_KEY` and run `docker compose up -d` again — a restart
alone keeps the old, empty value.

**One call suddenly takes 10–20 s.** Unsloth holds one active model. Something
else called another model id and unloaded the 26B; the next call loads it back.

**A prompt is refused for length.** `max_input_tokens` follows the context
Unsloth picked at load time (65536 on 2026-11-30). `GET /v1/status` on `:8888`
shows the live value.

**`{"error":"No connected db."}`** — Postgres did not come up. `docker compose ps`.
