# Lesson 50 — LangGraph in practice · presentation

A 62-slide HTML deck for [`50_practical`](../), about 128 minutes with the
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

## Structure (≈ 128 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | From one agent to a graph | 16 | — theory only |
| 02 | Insurance · claim intake · 2 replicas | 26 | 1 · `1_insurance_claim_intake/backend` · 2 · its `server.py`, `k8s/` |
| 03 | HR · CV screening · a Job per opening | 24 | 3 · `2_hr_cv_screening/agent` · 4 · its `backend/`, `k8s/` |
| 04 | Telecom · support router · 2 replicas | 26 | 5 · `3_telecom_support_router/backend` · 6 · its `server.py`, `frontend/`, `k8s/` |
| 05 | Logistics · shipment exceptions · queue + workers | 26 | 7 · `4_logistics_shipment_exceptions/backend` · 8 · its `worker.py`, `k8s/` |
| 06 | Wrap-up | 10 | — theory only |

Section 01 is theory: what the LangGraph lessons and the LangChain practical
already gave us, the signs that one agent is not enough, the three kinds of
node (model, code, a person — 13 of the 26 nodes are plain code), the one
question that picks the Kubernetes shape ("does the work end, and who starts
it?"), four rules for all four, and the k3d cluster of the LangChain practical
with four new namespaces. There is no cluster code stop: the cluster exists.

Each use case then has the same beats, as in the LangChain deck: the job (with
the real-world source) → the graph (purple = model, grey = code, orange = a
person) → the key LangGraph part → what went wrong on the first runs → a dark
**"Now let's look at the code"** slide → its deploy part: an architecture
slide (every Kubernetes object in its namespace, which pod gets which Secret),
the deploy details and what we saw in the cluster, and a second code stop.

Every number comes from the "What we saw" tables of the example READMEs
(2026-10-23 in kind, 2026-10-24/25 in k3d). The terminal output on the code
stops is from real runs on 2026-10-25. Every real-world claim links its primary
source.

Before the session: start the k3d cluster `langchain-agents`
([`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/)),
then run `./k8s/deploy.sh` once in each example folder (it builds, imports and
applies). Keep Headlamp or a terminal with `kubectl -n <namespace> get pods -w`
next to the browser. The AI gateway (LiteLLM, `:24000`) must be up for every
code stop.

## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style, copied from `1_langchain/50_practical/presentation` |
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
