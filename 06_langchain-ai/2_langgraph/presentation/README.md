# LangGraph — presentation

A 64-slide HTML deck for the generic LangGraph lessons `00_basics` → `06_agents`,
about 123 minutes with the ten code stops. It is part 2 of 3: it starts by
resolving the limits of one agent from the
[LangChain deck](../../1_langchain/presentation/), and it ends with the limits
of a graph on a long task, which the
[Deep Agents deck](../../3_deepagents/presentation/) resolves. No build step and
no dependencies — open `index.html` in a browser.

```bash
open index.html              # macOS
```

The practical lesson [`50_practical`](../50_practical/) has its own deck in
[`50_practical/presentation`](../50_practical/presentation/).

## The three decks

| Part | Deck | Ends with | The next deck starts with |
|---|---|---|---|
| 1 | [`1_langchain/presentation`](../../1_langchain/presentation/) | five limits of one agent | — |
| 2 | `2_langgraph/presentation` | five limits of a graph on a long task | the LangChain limits, answered |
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

## Structure (≈ 123 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | LangChain vs LangGraph | 18 | — theory only · picks up the LangChain limits |
| 02 | The building blocks | 16 | 1 · `00_basics` |
| 03 | Anything in a node | 26 | 2 · `01_simple/1_llm_call` + `2_multiple` · 3 · `3_rag` · 4 · `4_human` · 5 · `5_subgraph` |
| 04 | Chat | 8 | 6 · `03_chat` |
| 05 | The agent loop | 14 | 7 · `05_agent` |
| 06 | Many agents | 27 | 8 · `06_agents/1_collaboration` + `2_agent_as_tool` · 9 · `3_supervision` · 10 · `4a_swarm` + `4b_swarm` |
| 07 | Wrap-up | 6 | — theory only |
| 08 | The limits of a graph | 8 | — theory only · the bridge to Deep Agents |

Section 01 opens with the five limits of one agent from the end of the
LangChain deck (no fixed order, one step at a time, no team, no check in code,
a person only before a tool) and maps each one to the section of this deck
that answers it. Then it compares the two levels of the stack: who picks the
next step (the model in `create_agent`, your edges in a `StateGraph`), the three levels
(Deep Agents → LangChain → LangGraph, quoted from the LangGraph overview page),
the graph that `05_agent/2_react` draws for `create_agent`, the same agent
written both ways, an eight-row side-by-side table, and when to pick which.

Section 06 puts the supervisor next to the agent as a tool, right after the
supervisor slide. A supervisor routes: its menu tools take no arguments, so it
picks who works, and the worker reads the whole shared list to find its part.
A controller delegates: the model writes the task into the tool argument, the
worker sees only that string, and many workers can run in one turn. The
supervisor's routing is your code (a model inside it is your choice); the
controller's routing is the model. The Deep Agents `task` tool is the second
pattern.

Section 08 is fair to LangGraph: the runtime is built for long runs (the docs
say "long-running, stateful agents"). What a long, open task still lacks is the
harness — a plan, files for notes and big results, helpers with their own
context, instructions on demand, a summary. The evidence comes from the lesson
code: `06_agents/3_supervision/graph.py` sends `state["messages"]` to the
supervisor on every turn. Limits 4 and 5 are measured against the best pattern
for helpers, `2_agent_as_tool`: a helper there already has its own context, but
only one string comes back, and it is a bare `create_agent` with one `@tool`
wrapper each. The last content slides map each limit to the Deep Agents lesson
that answers it.

Node colours in every diagram: purple border = a model call, grey = plain code,
orange = a person (the same as in the practical deck).

## Where the numbers come from

- The terminal output on the `00_basics` slides (reducers, parallel, if, loop,
  `InvalidUpdateError`, `GraphRecursionError`) is from real runs on 2026-10-30,
  langgraph 1.2.8. Two rows change one line of the example (the commented
  `data` type) or pass `{"recursion_limit": 5}`.
- `DEFAULT_RECURSION_LIMIT = 10007` is read from the installed langgraph 1.2.8
  (`langgraph/_internal/_config.py`).
- Line counts (91 / 173 / 198) are the three `05_agent/*/main.py` files.
- The terminals on the code stops of the model examples say “what to look for”:
  they show the shape of the output, not a recorded run, because the text
  changes on every run.
- Quotes about LangChain, LangGraph and Deep Agents link the primary source:
  [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview)
  and [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents).

## Before the session

| Code stop | Needs |
|---|---|
| 1 | nothing — no model, no key |
| 2, 4, 6, 7 | `OPENAI_API_KEY` (+ `TAVILY_API_KEY` for 2 and 7) in the folder `.env` |
| 3, 5 | LM Studio on `:1234` with `google/gemma-4-e4b` and `text-embedding-nomic-embed-text-v1.5` (+ Tavily for 5) |
| 8, 9, 10 (4b) | OpenAI + Tavily keys and a Python code-interpreter MCP server on `:8056` (`Version_2/2_MCP/10_MY_Code_interpreter/2_local/http`) |

## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style, copied from `50_practical/presentation` |
| `deck.js` | the slide engine, the same copy; the footer label comes from `<body data-deck="…">` |

Slide 8 shows `../05_agent/2_react/graph.png`, so keep the deck in this folder.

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
