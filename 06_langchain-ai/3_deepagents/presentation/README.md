# Deep Agents — presentation

A 37-slide HTML deck for the generic Deep Agents lessons `01_basics` →
`07_subagents`, about 87 minutes with the six code stops. It is part 3
of 3: it starts with the limits of a graph from the
[LangGraph deck](../../2_langgraph/presentation/) and resolves them. No build
step and no dependencies — open `index.html` in a browser.

```bash
open index.html              # macOS
```

The practical lesson [`50_practical`](../50_practical/) has its own deck in
[`50_practical/presentation`](../50_practical/presentation/).

## The three decks

| Part | Deck | Ends with | The next deck starts with |
|---|---|---|---|
| 1 | [`1_langchain/presentation`](../../1_langchain/presentation/) | five limits of one agent | — |
| 2 | [`2_langgraph/presentation`](../../2_langgraph/presentation/) | five limits of a graph on a long task | the LangChain limits, answered |
| 3 | `3_deepagents/presentation` | the whole chapter in one table | the LangGraph limits, answered |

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

## Structure (≈ 87 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | From a graph to a harness | 14 | — theory only · picks up the LangGraph limits |
| 02 | The basics | 16 | 1 · `01_basics` · 2 · `02_custom_tools` + `03_mcp` |
| 03 | Files and memory | 18 | 3 · `04_backends` |
| 04 | Skills and a person | 14 | 4 · `05_skills` · 5 · `06_human_in_loop` |
| 05 | Sub-agents | 17 | 6 · `07_subagents` |
| 06 | Wrap-up | 8 | — theory only · the whole chapter |

Section 01 answers the five limits from the end of the LangGraph deck:
unknown steps and no plan (`write_todos`), the context fills (files, offloaded
tool results, a summary), one string back (a helper shares the main agent's
files), and a bare helper (every sub-agent gets file tools and a summary,
`general-purpose` comes free, a new one is a dict). Limits 4 and 5 are
measured against `2_agent_as_tool`, the best LangGraph pattern for helpers —
not against the supervisor. Then it opens `create_deep_agent`: `create_agent`
plus a stack of middlewares.

Sub-agents come after files, skills and the person on purpose: a sub-agent
can carry its own file rules (`permissions`), `skills` and `interrupt_on`, so
section 05 reuses sections 03 and 04. Section 05 ends with a three-way table
before its code stop: the LangGraph supervisor, the LangGraph agent as a tool,
and Deep Agents sub-agents. A sub-agent is the agent-as-tool pattern, not a
supervisor: the model writes the task into `description`, the helper starts on
a fresh message list, and only its final text comes back. Deep Agents adds one
generic `task` tool, shared files, and a default stack in every helper.

## Where the facts come from

- The middleware stack, the `return create_agent(...)` line, the default
  `recursion_limit` of `9_999`, the `general-purpose` sub-agent rule, the
  `task` tool description, the `/large_tool_results/` offloading text, and the
  skills prompt are read from the installed **deepagents 0.7.34**
  (`deepagents/graph.py`, `middleware/subagents.py`, `middleware/filesystem.py`,
  `middleware/skills.py`), checked again on 2026-11-06.
- The local-model settings (`recursion_limit` 50, `max_tokens` 8192, timeout
  3600 s, 26B not 4B) come from `01_basics/model.py` and the chapter README.
- The backend tables and the "things that bite" come from `04_backends/README.md`.
- The sub-agent keys and their defaults ("its own stack") are read from the
  `SubAgent` type in `middleware/subagents.py` and from `graph.py`, deepagents
  0.7.34. The "not a supervisor" table reads `HumanMessage(content=description)`
  and `mode: "isolated" | "fork"` from `middleware/subagents.py`, and the two
  LangGraph columns from `2_langgraph/06_agents/3_supervision/graph.py` and
  `2_agent_as_tool/main.py`. The "one pause stops the run" card was checked with every key of
  `07_subagents/main.py` turned on, on a fake model.
- The skills code stop shows the report file that is in the lesson folder now
  (`05_skills/output/website_redesign_report.md`, file date 2026-11-06, the run
  on deepagents 0.7.34). A new run writes a new one.
- The terminals marked "what to look for" show the shape of the output, not a
  recorded run.
- Quotes link the primary source:
  [Deep Agents overview](https://docs.langchain.com/oss/python/deepagents/overview)
  and [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview).

## Before the session

| Code stop | Needs |
|---|---|
| 1–6 | Unsloth Studio on `:8888` with `unsloth/gemma-4-26B-A4B-it-qat-GGUF`, and the AI gateway from the `ai-gateway` repo (`podman compose up -d` in `litellm/`, `:24000`, alias `unsloth-gemma4-26b`) |

## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style, copied from `2_langgraph/presentation` |
| `deck.js` | the slide engine, the same copy; the footer label comes from `<body data-deck="…">` |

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
