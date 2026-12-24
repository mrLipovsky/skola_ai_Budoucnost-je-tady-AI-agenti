# LangChain — presentation

A 39-slide HTML deck for the generic LangChain lessons `01_model` → `21_human_in_loop`,
about 98 minutes with the nine code stops. It is part 1 of 3: it ends with the
limits of one agent, and the [LangGraph deck](../../2_langgraph/presentation/)
starts by resolving them. No build step and no dependencies — open `index.html`
in a browser.

```bash
open index.html              # macOS
```

The practical lesson [`50_practical`](../50_practical/) has its own deck in
[`50_practical/presentation`](../50_practical/presentation/).

## The three decks

| Part | Deck | Ends with | The next deck starts with |
|---|---|---|---|
| 1 | `1_langchain/presentation` | five limits of one agent | — |
| 2 | [`2_langgraph/presentation`](../../2_langgraph/presentation/) | five limits of a graph on a long task | the LangChain limits, answered |
| 3 | [`3_deepagents/presentation`](../../3_deepagents/presentation/) | the whole chapter in one table | the LangGraph limits, answered |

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

## Structure (≈ 98 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | The model | 18 | 1 · `01_model` · 2 · `02_model_custom_tools` + `03_model_mcp` + `04_model_structured_output` |
| 02 | One agent | 22 | 3 · `10_agent` + `11_agent_custom_tools` · 4 · `12_agent_mcp` · 5 · `13_agent_structured_output` |
| 03 | Runtime and memory | 22 | 6 · `14_agent_runtime` · 7 · `15_agent_short_term_memory` + `16_agent_long_term_memory` |
| 04 | Middleware and a person | 20 | 8 · `20_middleware` · 9 · `21_human_in_loop` |
| 05 | Wrap-up | 6 | — theory only |
| 06 | The limits of one agent | 10 | — theory only · the bridge to LangGraph |

Section 06 lists five limits, each with evidence from the lessons: no fixed
order (13), one step at a time, no team of experts (20/6), no check in code
(20/2), a person only before a tool (21). Their one cause: the model owns the
control flow. The last content slide maps each limit to the LangGraph lesson
that answers it.

## Where the numbers come from

- Every number on a slide comes from a "What we saw" table or a real run in a
  lesson README: `13_agent_structured_output` (2026-10-23, `521.08`, the
  invented `427.78` / `449.68`, the 63 s after `--fail`), `14_agent_runtime`,
  `15_agent_short_term_memory` (6 messages, 9 checkpoints), and
  `20_middleware` (2026-10-24, Gemma 4 E4B).
- The terminals marked "what to look for" show the shape of the output, not a
  recorded run, because the text changes on every run.
- Quotes about LangChain and agents link the primary source:
  [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview)
  and [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents).

## Before the session

| Code stop | Needs |
|---|---|
| 1–9 | Unsloth Studio on `:8888` with `unsloth/gemma-4-E4B-it-qat-GGUF` and `UNSLOTH_API_KEY` in the folder `.env` |
| 1 | the cloud folders need their own keys (OpenAI, Anthropic, Hugging Face) — optional |
| 2, 4 | `npx` for Playwright MCP; 4 also needs the internet |
| 7 | Postgres with pgvector: `docker compose up -d` in `15_agent_short_term_memory` (host port `5436`) |
| 8 | Podman for the shell part of `7_agent_tools.py` |

## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style, copied from `2_langgraph/presentation` |
| `deck.js` | the slide engine, the same copy; the footer label comes from `<body data-deck="…">` |

Slide 38 shows `../../2_langgraph/05_agent/2_react/graph.png`, so keep the deck
in this folder.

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
