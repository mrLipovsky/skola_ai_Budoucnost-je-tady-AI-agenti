# Lesson 50 — Deep agents in practice · presentation

A 61-slide HTML deck for [`50_practical`](../), about 130 minutes with the
eight code stops. No build step and no dependencies — open `index.html` in a browser.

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

## Structure (≈ 130 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | From a graph to a deep agent | 16 | — theory only |
| 02 | Legal · due diligence · a Job per data room | 26 | 1 · `1_legal_due_diligence/agent` · 2 · its `backend/`, `k8s/` |
| 03 | Energy · grid losses · a Job + a sandbox Pod | 26 | 3 · `2_energy_grid_losses` agent + sandbox · 4 · its `k8s/` |
| 04 | IT operations · incidents · a Deployment | 26 | 5 · `3_it_ops_incidents/service` · 6 · its `server.py`, `runner.py`, `k8s/` |
| 05 | Pharma · literature check · CronJob → Job | 26 | 7 · `4_pharma_literature/agent` · 8 · its `backend/`, `k8s/` |
| 06 | Wrap-up | 10 | — theory only |

Section 01 is theory: what the deepagents lessons and the two practicals
already gave us, the signs that a graph is not enough, the switches of
`create_deep_agent` and which example uses which, why the 26B-A4B model
(and the `retry_runaway` middleware all four need), the Kubernetes shape of
each job, four rules for all four, and the k3d cluster with four new
namespaces. There is no cluster code stop: the cluster exists.

Each use case then has the same beats as the LangChain and LangGraph decks:
the job (with the real-world source) → the design (purple = model, grey =
code, orange = a person) → the key deepagents part → what went wrong on the
first runs → a dark **"Now let's look at the code"** slide → its deploy part:
an architecture slide (every Kubernetes object in its namespace, which pod
gets which Secret), the deploy details and what we saw in the cluster, and a
second code stop.

Every number comes from the "What we saw" sections of the example READMEs
(2026-10-24 and 25, laptop and k3d). The terminal output on code stops 1, 3
and 7 is from real runs on 2026-10-25. Code stop 5 needs a broken app in the
cluster, so it shows the commands and what to expect, not a recorded run.
Every real-world claim links its primary source; the two GVP Module VI
quotes were checked against the EMA PDF.

Before the session: start the k3d cluster `langchain-agents`
([`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/)),
then run `./k8s/deploy.sh` once in each example folder (it builds, imports and
applies). Build the sandbox image for the laptop demo of example 2:
`podman build -t localhost/grid-sandbox:1.0 2_energy_grid_losses/sandbox`.
Keep Headlamp or a terminal with `kubectl -n <namespace> get jobs,pods -w`
next to the browser. The AI gateway (LiteLLM, `:24000`) with the alias
`unsloth-gemma4-26b` must be up for every code stop. A run takes minutes:
start it, then walk through the code while it works.

## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style, copied from `2_langgraph/50_practical/presentation` |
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
