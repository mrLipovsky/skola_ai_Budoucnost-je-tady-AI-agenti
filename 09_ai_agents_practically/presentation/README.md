# AI agents, practically — presentation

A 52-slide HTML deck for the five examples of
[`09_ai_agents_practically`](../), about 106 minutes with the seven code stops.
No build step and no dependencies — open `index.html` in a browser.

```bash
open index.html              # macOS
```

## Keys

| Key | Does |
|---|---|
| `→` `Space` `PgDn` | next step, then next slide (clickers work) |
| `←` `PgUp` | previous step / slide |
| `12` `Enter` | jump to slide 12 |
| `O` | overview of all slides, grouped by section |
| `N` | speaker notes (bottom drawer) |
| `P` | presenter window: notes, next slide, timer, ahead/behind the plan |
| `F` | fullscreen |
| `B` | black screen |
| `?` | help |

## Structure (≈ 106 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | The setup | 12 | 1 · `0_infra` |
| 02 | Support desk | 18 | 2 · `1_customer_support_agent` |
| 03 | Data analyst | 16 | 3 · `2_data_analyst_agent` |
| 04 | Invoice intake | 16 | 4 · `3_document_intake_agent` |
| 05 | Research team | 14 | 5 · `4_research_team_agent` |
| 06 | Production service | 22 | 6 · `5_production_service` · 7 · its `evals/` |
| 07 | Wrap-up | 8 | — theory only |

Section 01 shows the five examples and the one new problem each solves, the
LiteLLM gateway with its four aliases (`agent`, `chat`, `judge`, `embed`), the
`structured()` helper that every lesson copies, and the one rule of the
chapter: the model proposes, code decides.

Each example then has the same beats: the job → the graph → the key part in
code → what went wrong on the first runs → a dark **"Now let's look at the
code"** slide. The graphs use one colour code: purple outline = one model call,
purple fill = an agent loop, grey = plain code, orange = a person.

Section 06 adds a sequence diagram of the "kill the server" test and the eval
suite. Section 07 ends with a map of all five, eight lessons from the local
model, and one exercise per example.

## Where the numbers come from

- The lesson READMEs (the "worth stealing" and "found by running it" parts) and
  the long comments in `agent.py`, `model.py`, `db.py`, `graph.py` and
  `rules.py`.
- The committed outputs: `3_document_intake_agent/output/summary.json` and
  `exceptions.md`, `4_research_team_agent/output/brief.md`,
  `5_production_service/evals/report.md` (run 2026-08-10), and the chart PNG of
  lesson 2.
- Terminals marked "real run" or "committed run" are real output. Terminals
  marked "what to look for" show the shape of the output, not a recorded run,
  because the model's words change on every run.

## Before the session

| Code stop | Needs |
|---|---|
| 1–7 | the gateway: `docker compose up -d` in `0_infra`, with the OpenRouter key in `.env` |
| 1–7 | LM Studio with `google/gemma-4-26b-a4b`: `lms unload --all && lms load google/gemma-4-26b-a4b --gpu max` |
| 2, 6 | LM Studio also serves `text-embedding-nomic-embed-text-v1.5` — the KB index has no cloud fallback |
| 2, 3, 6 | `uv run seed.py` once in the example folder |
| 5 | the internet (DuckDuckGo search) |
| 7 | `OPENROUTER_API_KEY` for the judge — without it the report says "not run" |

## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style, copied from `06_langchain-ai/1_langchain/presentation` |
| `deck.js` | the slide engine, the same copy; the footer label comes from `<body data-deck="…">` |

Slide 19 shows `../2_data_analyst_agent/charts/what-were-the-top-5-product-categories-by-revenue.png`,
so keep the deck in this folder.

## Editing

- A new slide is a `<section class="slide">` with an `<aside class="notes">`.
- `class="f"` reveals an element on the next step. `data-step="2"` shows it from
  step 2; `data-step="2-3"` only on steps 2–3.
- Code blocks: `<pre class="code" data-lang="py|json|bash|toml|yaml|docker|text">`.
  `data-lines="1-13@1-1 15-20@2-2"` lights lines on one step and dims the rest.
- `index.html?audit` measures every slide at its last step and writes anything
  that leaves the safe area into `<pre id="audit">` at the end of the page.
  Headless check: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --dump-dom "file://$PWD/index.html?audit"`.
  It does not look inside SVGs: check the diagram slides with `?shot#N`.
- `index.html?shot#12` opens slide 12 with all its steps shown (for screenshots).
