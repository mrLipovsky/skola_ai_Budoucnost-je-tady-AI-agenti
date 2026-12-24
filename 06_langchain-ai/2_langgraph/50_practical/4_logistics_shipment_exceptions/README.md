# 4 · Logistics — shipment exceptions through a queue

Danube Freight (a fictional road-freight company) gets events from its
carriers' systems as webhooks, any time of day:

| Event | Shipment | What the graph does |
|---|---|---|
| EVT-1 `DELAY` — gearbox failure at Rozvadov, about 9 hours | gearbox housings for a just-in-time plant | books a replacement truck (1,450 EUR, arrives 03:00 — in time) |
| EVT-2 `DELIVERY_FAILED` — nobody at home, twice | a sofa and a wardrobe, 140 kg | plans the pickup point → **rejected** (max 30 kg) → plans an evening delivery |
| EVT-3 `TEMP_ALARM` — the reefer showed 9.4 °C for 25 minutes | vaccines | no plan: straight to a person (the quality team) |
| EVT-4 `CUSTOMS_HOLD` — the EUR.1 certificate is missing | TV sets from Serbia | 3 plans, each breaks a rule (too late, too late, 7,700 EUR) → a person decides |

The model **proposes**, the code **decides**. A plan that breaks a rule goes back
to the model with the problems — a loop in the graph, at most 3 times.

Real world: C.H. Robinson's AI agents chase missed truck pickups: "95% of
checks on missed LTL pickups have been automated, saving over 350 hours of
manual work per day"
([C.H. Robinson, 2026-01-26](https://www.chrobinson.com/en-us/about-us/newsroom/press-releases/2026/chrobinson-lean-ai-agents-for-ltl-pickup-efficiency/)).

## The graph

```text
triage ─ gather ─┬─ plan ── check ─┬─ act ── END          plan = the model, check = code
                 │    ▲            │
                 │    └─ problems ─┤   at most 3 plans
                 │                 │
                 └─────────────────┴─ escalate ── act      escalate = interrupt(): ops decides
```

| Node | Who | What |
|---|---|---|
| `triage` | code | a temperature alarm goes to a person at once |
| `gather` | code | the shipment and the carriers' options (in real life: the carrier marketplace API) |
| `plan` | model | `Plan(option_id, reason, customer_message)`, with every earlier rejected plan and why |
| `check` | code | the deadline, the 2,500 EUR limit, cooling, weight, the customer is at home, and the new time must be in the customer message |
| `escalate` | a person | `interrupt()` — the ops person picks an option in the UI |
| `act` | code | books the option and sends the message (here: writes them down) |

## Building blocks

- a loop with a bound: `check` → `plan` again, `MAX_PLANS = 3`
- `Annotated[list, operator.add]` — the history of checked plans
- `interrupt()` and `Command(resume=...)` — ops decides, days later if needed
- a checkpointer with **one thread per event** (`thread_id = event_id`)
- Celery + Redis: a queue between the webhook and the graph

## How it runs: a queue and workers

A storm can bring 500 events in a minute. The webhook must answer the carrier
at once, and the model server must not get 500 calls at once. So there is a
**queue** in the middle:

```text
carriers ──► api × 2 ──► Redis (the queue) ──► worker × 2 ──► the model
  webhook     202 in        │                   the graph       (at most 2 × 2 calls)
              ms            │                      │
 ops UI ──► frontend ──► api × 2 ◄──── Postgres ◄──┘  events + checkpoints
```

- **api** (Deployment, Service): writes the event and puts its id into Redis.
  It answers `202` in milliseconds and calls no model — it has no model key.
- **worker** (Deployment, **no Service**): `celery ... worker --pool threads
  --concurrency 2`. Nobody calls a worker; the worker takes work from Redis.
  More events → more worker replicas (by hand, or KEDA on the queue length).
- **Redis** (StatefulSet with a disk): the queue is state too.
- The API and the worker are **one image** with two commands.

**At least once, never lost.** `task_acks_late=True`: Redis deletes a message
only after the task has finished. A worker that dies in the middle leaves the
message in Redis, and after the visibility timeout another worker gets it. So a
task can run twice — and that is safe: the graph saved each step under
`thread_id = event_id`, and the second run goes on from the last saved step.
A duplicate webhook does nothing: `event_id` is the primary key.

**The time budget.** The visibility timeout (600 s) must be longer than the
longest run (3 plans × 60 s timeout × 2 tries = 360 s). Else Redis gives an
event to a second worker while the first one still works on it.

## Folders

| Folder | What | Image |
|---|---|---|
| `backend/` | `graph.py`, `rules.py` (the rules in code), `worker.py` (Celery tasks), `server.py` (webhook + API), `events.py`, `checkpointer.py`, `main.py` (terminal), `data/freight.json` | `logistics-backend` (API and worker) |
| `frontend/` | React + TypeScript (Vite): a carrier simulator, the queue, every plan and its problems, the ops decisions | `logistics-frontend` (nginx) |
| `k8s/` | namespace `logistics`, `secrets.yaml` (local default keys), `settings.yaml`, Postgres, Redis, api, worker, frontend | |

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The graph asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `backend/.env.example`).

**1 · The graph alone (the terminal)** — no queue. You are ops.

```bash
cd backend && uv sync
uv run main.py          # all 4 events; for EVT-3 and EVT-4 you pick the option
uv run main.py 4        # only the customs hold
```

**2 · The queue on the laptop** — Redis in a container, then four terminals.

```bash
docker run -d --name lg50-redis -p 6379:6379 docker.io/library/redis:7

cd backend && uv run server.py                                                    # http://localhost:8104
cd backend && uv run celery -A worker worker --pool threads --concurrency 2 -n w1@%h --loglevel info
cd backend && uv run celery -A worker worker --pool threads --concurrency 2 -n w2@%h --loglevel info
cd frontend && npm install && npm run dev                                         # http://localhost:5184
```

Kill a worker in the middle of EVT-4 (`kill -9`) and watch the other one go on.
With `VISIBILITY_TIMEOUT=30` in front of the worker commands you wait about a
minute, not ten.

**3 · In Kubernetes** — the k3d cluster from
[`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/),
created once for all examples. On Podman, write `podman` for `docker`.

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/logistics-backend:1.0 backend
docker build --load -t localhost/logistics-frontend:1.0 frontend
k3d image import localhost/logistics-backend:1.0 localhost/logistics-frontend:1.0 \
  -c langchain-agents                                         # Postgres and Redis: the nodes pull them

kubectl apply -k k8s/
kubectl -n logistics port-forward svc/frontend 8093:80                # http://localhost:8093
```

More workers: `kubectl -n logistics scale deploy/worker --replicas=4`. Watch
them: `kubectl -n logistics logs -f deploy/worker`.

## What we saw

Measured on 2026-10-23 in kind (v0.33.0, Kubernetes v1.37.0, Podman, Gemma 4 E4B).
The **k3d** row is from 2026-10-24, in the cluster of
[`0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/) (k3d v5.9.0, K3s v1.36.4):

| Test | Result |
|---|---|
| terminal: EVT-1 / EVT-2 / EVT-4 | 1 plan, 4.5 s / 2 plans, 10.7 s / 3 plans + escalate, 22.3 s |
| the webhook | `202` in 14 ms (laptop), 17 ms (cluster) |
| the same event twice · an unknown shipment | `200 duplicate` · `422` |
| ops picks an option that does not exist · decides twice | `400` · `409` |
| laptop: 4 events, 2 workers, ops decides 2 | all done after 49 s |
| cluster: 4 events + a storm of 10 | 10 waited in Redis; never more than 4 runs at once; 14 done after 81 s |
| **k3d**: 4 events, ops decides EVT-3 and EVT-4 | all 4 done after 43 s · EVT-1 1 plan, EVT-2 2, EVT-4 3, EVT-3 straight to ops |
| laptop: **`kill -9` the worker** after EVT-4's first plan | 72 s later Redis gave the task to the other worker; it went on at `plan`, kept plan 1, made 2 more |
| cluster: **`kubectl delete pod`** of the worker in the middle of EVT-4 | SIGTERM → Celery finished the run (plans 2 and 3), then the pod ended; a new pod took its place |
| cluster: Redis deleted and started again | the workers reconnected; the next event was done after 8 s |
| images | backend 463 MB · frontend 55.7 MB · redis 139 MB |

- **The first API pods crashed:** `graph.py` built the model client at import,
  and the API has no model key — on purpose, it never calls the model. Now
  the client is built on the first plan (`@cache def planner()`).
- **An ops decision waits in the same queue as new events.** In the storm test
  it went in behind 10 events. A real desk gives decisions their own queue
  (`task_routes`) and its own workers.
- **The model booked a delivery at 10:00 for a customer who "works until
  17:00"** — and wrote "during the customer's working hours" as the reason
  (1 of 2 runs). A soft fact in the notes is only as good as the model's
  reading, so it is a rule now: `at_home_after` in the data, checked in
  `rules.py`. 3 of 3 runs then ended with the evening delivery; in one of them
  the check rejected the morning slot first.
- **The model said "this evening" for tomorrow.** It does not know the time.
  The prompt now starts with the time the event arrived; 2 of 2 runs then
  said "tomorrow, 2026-10-24".
- **The first 2 worker pods needed the full 180 s grace time to stop**, while
  they were idle. They ran the older image (the model client built at import).
  With the final image idle workers stopped in seconds: 2 single deletes
  (1 s each) and 1 rollout. Not explained.
- **The customer message must contain the new time.** It is a rule in
  `check`, not a wish in the prompt — a plan without "03:00" is rejected like
  a plan that is too expensive.

## Clean up

```bash
kubectl delete namespace logistics
docker rm -f lg50-redis      # the laptop's Redis
```
