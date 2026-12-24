# 50 · LangGraph in practice — four real workflows

The LangChain practical (`../../1_langchain/50_practical`) built four **single
agents**: one model, one prompt, a few tools. This lesson builds four jobs that
one agent cannot do well alone. Each is a **graph**: some steps run at the same
time, some steps are plain code, some loop, and some wait for a person.

Open the deck first: [`presentation/index.html`](presentation/index.html).
After each use case, a dark **"Now let's look at the code"** slide names the
folder to open.

## The four graphs

| # | Industry | The graph | LangGraph building blocks | The one new idea |
|---|---|---|---|---|
| [1](1_insurance_claim_intake/) | Insurance | **Car claim intake**: extract → 3 checks in parallel → triage → fast track or an adjuster → letter | fan-out / fan-in, conditional edges, `interrupt()` | Code decides the route; **a person decides the money** |
| [2](2_hr_cv_screening/) | HR | **CV screening** for one opening: one branch per CV → rank → summary | `Send` (map-reduce), a reducer, `max_concurrency`, `RetryPolicy` | **Every "yes" needs proof** that code can find in the CV |
| [3](3_telecom_support_router/) | Telecom | **Support router**: the model picks billing, tech, sales or a person; one chat moves between them | `create_agent` as a node, `RemoveMessage`, `config` in tools, `subgraphs=True` streaming | **Check the reply against the CRM**, not only the prompt |
| [4](4_logistics_shipment_exceptions/) | Logistics | **Shipment exceptions**: the model plans, code checks, loop at most 3 times, or ops decides | a bounded loop, `interrupt()`, one thread per event | **A queue** between the world and the model |

> **The model proposes. Code checks. A person decides what code cannot.**
> In all four graphs the rules with money, law and safety are plain code. The
> model reads, plans and writes. When a plan breaks a rule, the graph says
> why and the model tries again — or a person takes over.

## Each one deployed, in the shape that fits it

Every graph runs as a real application: a **backend**, a **frontend** (React +
TypeScript, served by nginx), a `Dockerfile` for each side, and a `k8s/` folder
with its own namespace. The question that picks the Kubernetes resource:
**does the work end, and who starts it?**

| # | The shape of the work | Kubernetes | Where the state lives |
|---|---|---|---|
| 1 | claims at any time; an adjuster answers days later | **Deployment + Service** (2 replicas), the graph inside | checkpoints + claims in Postgres |
| 2 | one opening in, one shortlist out — it ends | **Job** per opening, created by the backend | screenings in Postgres; the Job fetches the CVs and sends the result back |
| 3 | a chat that waits for the next message | **Deployment + Service** (2 replicas), the graph inside | chats + CRM in Postgres |
| 4 | events in bursts, from other systems | **API Deployment + worker Deployment + Redis** (Celery) | events + checkpoints in Postgres, the queue in Redis |

Four rules hold for all four:

- **A pause is a row, not a process.** `interrupt()` saves the run in the
  checkpoint store and the call ends. The answer — a minute or a week later,
  on any pod — loads the run and goes on.
- **State lives outside the pod.** On the laptop a SQLite file, in the cluster
  Postgres (`CHECKPOINT_URL`). Any replica answers; a restart loses nothing.
- **Settings and secrets come from outside**, and a pod gets only the secrets
  it needs: the backends of examples 2 and 4 call no model, so they have no
  model key.
- **Protect the model server.** `max_concurrency` (example 2) and the worker
  count (example 4) limit how many calls hit the model at once.

## Run them

Every Python folder is its own `uv` project. All four ask the AI gateway for the
same model as the LangChain lessons: the alias `unsloth-gemma4-e4b` on LiteLLM
from the `ai-gateway` repo (`http://localhost:24000/v1`), and the gateway sends
the call to `unsloth/gemma-4-E4B-it-qat-GGUF` in Unsloth Studio. The defaults
need no `.env` (see `.env.example` for another gateway, key or alias). Everything runs offline on local JSON files.

The graph in the terminal:

```bash
cd 1_insurance_claim_intake/backend && uv sync && uv run main.py         # you are the adjuster
cd 2_hr_cv_screening/agent && uv sync && uv run main.py                  # 6 CVs, 4 at once
cd 3_telecom_support_router/backend && uv sync && uv run main.py --demo  # 5 messages, 4 teams
cd 4_logistics_shipment_exceptions/backend && uv sync && uv run main.py  # 4 events, you are ops
```

The web app on the laptop and the deployment: see the README of each folder.
All of them run in the k3d cluster of the LangChain practical —
[`1_langchain/50_practical/0_local_kubernetes`](../../1_langchain/50_practical/0_local_kubernetes/)
shows how to create it, put images in it and watch it (Headlamp). Each
example gets its own namespace (`claims`, `hr`, `telecom`, `logistics`).

| # | Backend | Frontend (dev) | port-forward in k3d |
|---|---|---|---|
| 1 | `:8101` | `:5181` | `:8090` |
| 2 | `:8102` | `:5182` | `:8091` |
| 3 | `:8103` | `:5183` | `:8092` |
| 4 | `:8104` + Redis `:6379` | `:5184` | `:8093` |

Measured on 2026-10-23 with Gemma 4 E4B on this Mac:

| # | In the terminal | Time | In kind (Podman), through the UI's API | Time |
|---|---|---|---|---|
| 1 | one claim, to the end or to the adjuster | 7.0–8.2 s | 4 claims on both pods; both pods deleted while a claim waited | 6.1–9.3 s per claim |
| 2 | 6 CVs, 4 at once (1 at a time: 46 s) | 26–32 s | 2 openings = 2 parallel Jobs | 51–71 s |
| 3 | 5-message chat | 21–26 s | 5 chats on both pods; both pods deleted in the middle of a chat | 0.6–7.1 s per message |
| 4 | one event (1–3 plans) | 4.5–22.3 s | 14 events through the queue, 2 workers × 2 threads | 81 s for all 14 |

The cluster tests again on 2026-10-24, in k3d (one run each): a claim to the
adjuster 5.6 s, both pods deleted, the decision on a new pod 2.5 s · 2 openings
= 2 Jobs, 49 s and 41 s · the 5-message demo 3.1–5.2 s per message, both pods
deleted after message 2 · 4 events, ops decides 2, all done after 43 s.

## What the small local model taught us

Every fix below was found by running the code.

- **It claimed an action it never did**: "I have applied a 10 EUR credit", no
  tool call (example 3). The LangChain practical saw the same with a claim.
  Fix: a `check` node compares the reply with the tool calls of this turn and
  sends it back.
- **It read a negative number the wrong way**: `saves_eur_per_month: -7.0`
  became "saves 7 EUR" (example 3). Fix: the tool returns a sentence written
  by code.
- **It ignored a soft fact**: "works until 17:00", and it booked 10:00
  (example 4). Fix: the fact became a rule in `check`.
- **It does not know today's date**: it asked for the invoice of 2023-10, and
  wrote "this evening" for tomorrow (examples 3, 4). Fix: the date goes into
  the prompt.
- **It quoted proof that is not there** (example 2). Fix: the code looks for
  every quote in the CV and counts the years itself.
- **A windscreen crack became "hail"** (example 1). Fix: a description for
  each value of the `Literal` field.
- **A missing list field failed a whole Job** (example 2). Fix: defaults on
  list fields, and `RetryPolicy` on the branch.

## What the deployment taught us

- **A dropped connection hung for 10 minutes**: the OpenAI client's default
  timeout is 600 s (example 1). Set `timeout` and `max_retries`, and in a
  queue keep the worst case below the visibility timeout (example 4).
- **The API crashed for want of a model key** it never uses (example 4): the
  model client was built at import. Build it on first use.
- **A killed worker lost nothing** (example 4): `acks_late` brought the event
  back, and the checkpoint let the next worker go on from the last step.
- **An ops decision waited behind a storm** (example 4): it shares the queue
  with new events. Give decisions their own queue.

## Exercises

- **Example 1:** add a fourth parallel check, `check_weather`, for hail
  claims (a stub with a date → yes/no). Only `graph.add_edge` changes.
- **Example 2:** add opening OPN-103 with its own CVs. Then set
  `MAX_CONCURRENCY` to 1, 2, 4 and 8 in `k8s/agent-settings.yaml` and time it.
- **Example 3:** add a fourth team, `roaming`, with one tool. What must change
  in the router's `Route` field?
- **Example 4:** route `worker.resume` to its own queue (`task_routes`) and run
  the storm again. How long does an ops decision wait now?
