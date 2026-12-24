# Lesson 50 — LangChain in practice · presentation

A 71-slide HTML deck for [`50_practical`](../), about 150 minutes with the
eleven code stops. No build step and no dependencies — open `index.html` in a browser.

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

## Structure (≈ 153 min)

| # | Section | Min | Code stops |
|---|---|---|---|
| 01 | One agent, real jobs · and where it runs | 26 | 1 · `0_local_kubernetes` |
| 02 | Automotive · service advisor · a Job per request | 23 | 2 · `1_automotive_service_advisor/agent` · 3 · its `backend/`, `k8s/` |
| 03 | E-commerce · shopping assistant · 2 replicas | 23 | 4 · `2_ecommerce_shopping_assistant/backend` · 5 · its `store_mcp_server/`, `k8s/` |
| 04 | Banking · fraud alert triage · a CronJob | 26 | 6 · `3_banking_fraud_triage/backend` · 7 · its `night_run.py`, `k8s/` |
| 05 | Airline · disruption assistant · 2 replicas | 23 | 8 · `4_airline_disruption_assistant/backend` · 9 · its `server.py`, `k8s/` |
| 06 | Memory · personal assistant · chats + facts · 2 replicas | 23 | 10 · `5_personal_assistant_memory/backend` · 11 · its `server.py`, `database.py`, `k8s/` |
| 07 | Wrap-up | 9 | — theory only |

There is no separate deploy section. Section 01 ends with what every
deployment needs: same code, three places to run → one question picks the
resource ("does the work end?") → two images per app → the k3d cluster on the
laptop, watched in Headlamp, and a code stop in `0_local_kubernetes`.

Each use case then has the same beats: the job (with real 2026 companies
doing it) → the design (a diagram, read vs write tools) → the key LangChain
part → what went wrong on the first runs → a dark **"Now let's look at the
code"** slide for the agent → its deploy part: an architecture slide (every
Kubernetes object in its namespace, what is always on, what comes and goes,
which pod gets which Secret), the deploy details and what we saw in the
cluster, and a second code stop for `backend/`, `frontend/` and `k8s/`. Two
shared ideas come where they are first needed: state lives outside the pod
(03, the first chat with 2 replicas) and a paused agent is a row, not a
process (05, the passenger's consent).

Before the session, create the k3d cluster `langchain-agents`
([`../0_local_kubernetes`](../0_local_kubernetes/)), build and
`k3d image import` the images, and apply each `k8s/` folder. The steps are in
the README of each example folder. Then stop the cluster
(`k3d cluster stop langchain-agents`). In code stop 1, show `k3d cluster list`
and `k3d cluster start langchain-agents` live: a second `create` stops with
"a cluster with that name already exists". The cluster needs the `subnet`
line of `cluster.yaml`, or a start can hang. Keep Headlamp or a terminal with
`kubectl get jobs,pods -w` next to the browser.

## Files

| File | What |
|---|---|
| `index.html` | the slides and their speaker notes (`<aside class="notes">`) |
| `deck.css` | Version_3 house style, copied from `02_MCP/v2/presentation`, plus a small block at the end |
| `deck.js` | the slide engine from `02_MCP/v2/presentation`; the footer label comes from `<body data-deck="…">` |

## Editing

- A new slide is a `<section class="slide">` with an `<aside class="notes">`.
- `class="f"` reveals an element on the next step. `data-step="2"` shows it from
  step 2; `data-step="2-3"` only on steps 2–3.
- Code blocks: `<pre class="code" data-lang="py|json|bash|toml|yaml|docker|text">`.
  `data-lines="1-13@1-1 15-20@2-2"` lights lines on one step and dims the rest.
- `index.html?audit` measures every slide at its last step and writes anything
  that leaves the safe area into `<pre id="audit">` at the end of the page.
  Headless check: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --dump-dom "file://$PWD/index.html?audit"`.
- `index.html?shot#12` opens slide 12 with all its steps shown (for screenshots).
