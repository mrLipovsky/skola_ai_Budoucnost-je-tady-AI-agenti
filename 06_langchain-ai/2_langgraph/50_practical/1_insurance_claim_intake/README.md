# 1 · Insurance — car claim intake

A policyholder reports a car claim in their own words:

> On 18 October 2026 my car was parked at the Tesco in Brno. Someone reversed
> into it and drove off. The rear bumper and the left tail light are broken.
> The body shop quoted 1,840 EUR.

The graph reads the report, checks the policy, the claim history and the
damage **at the same time**, and decides the route. A small, clean, covered
claim is paid at once. Every other claim waits for an adjuster — for minutes
or for days — and then the graph writes the letter to the customer.

Real world: Allianz runs claims like this with "seven task-specific AI agents
to handle everything from coverage checks to fraud detection", and "by design,
payout decisions are never automated"
([Allianz, Project Nemo, 2025-11-03](https://www.allianz.com/en/mediacenter/news/articles/251103-when-the-storm-clears-so-should-the-claim-queue.html)).

## The graph

```text
           ┌─ check_policy ──┐
extract ───┼─ check_history ─┼─ triage ─┬─ fast_track ─┬─ settle ─ write_letter
           └─ assess_damage ─┘          └─ adjuster ───┘
                                          interrupt(): a person decides
```

| Node | Who | What |
|---|---|---|
| `extract` | model | the report → `ClaimFacts` (date, peril, damage, estimate, police report) |
| `check_policy` | code | active on the loss date? peril covered? payout = min(estimate, sum insured) − deductible |
| `check_history` | code | new policy (< 30 days), 2+ claims in 3 years, a duplicate, theft without a police report |
| `assess_damage` | model | does the damage fit how it happened? severity, and up to 2 questions for the adjuster |
| `triage` | code | fast track only if covered, no signal, and ≤ 1,000 EUR. Even a "no" goes to a person |
| `adjuster` | a person | `interrupt()` — approve with an amount, or reject, plus a note |
| `settle`, `write_letter` | code, model | the payout (never above the policy limit), then the letter |

## Building blocks

- `StateGraph` with a parallel fan-out and a fan-in: `graph.add_edge([...], "triage")`
- `add_conditional_edges` — the route after triage
- `interrupt()` and `Command(resume=...)` — human in the loop
- a checkpointer: `InMemorySaver` (terminal), SQLite (laptop), Postgres (cluster)
- `with_structured_output(..., method="function_calling")`

## How it runs: a Deployment with the graph inside

Claims arrive at any time, and an adjuster answers hours later. So the backend
is a web server that never ends — a Kubernetes **Deployment** with 2 replicas.
The graph runs **inside** the backend process.

```text
 browser ──► frontend (nginx) ──► backend × 2 ──► Postgres
                                   the graph        checkpoints: every claim,
                                                    and the claims that wait
```

When a claim needs an adjuster, the graph saves the run in Postgres and the
HTTP call ends. **Nothing waits in a process.** The adjuster's decision — on any
replica, after any restart — loads the run and goes on from `adjuster`.

## Is a web server the right place for the agent?

Here, yes: one turn takes seconds, and a person waits for it. The rule of the
practical examples:

| The run | Where it belongs | Examples |
|---|---|---|
| seconds, a person waits for the answer | inside the web server, as here | shop, airline, insurance, telecom |
| minutes, or it must not be lost | a queue with workers, or one Job per run | logistics · automotive, HR, legal, energy |
| at a fixed time | a CronJob | banking |

A longer run does not belong here. Kubernetes stops a pod when it needs to: a
rollout, a scale down, a node drain, a node that dies, a pod out of memory. It
sends `SIGTERM`, waits 30 s by default, then kills the pod
([pod termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)).
uvicorn takes no new requests and lets the open turns finish
([graceful shutdown](https://uvicorn.dev/deployment/#graceful-shutdown)), but
only for those 30 s. A longer turn is cut off. The checkpointer keeps every
finished step, so the chat is not lost, but this code does not finish the
broken turn.

The wait for the adjuster is not a running run. It is a saved row, and no
pod holds it: only the steps before and after it run in a pod.

A production web server with agents inside adds these (not built here):

- `terminationGracePeriodSeconds` longer than the longest turn, and a short
  `preStop` sleep, so the Service stops sending requests before the stop
- a limit of turns per pod (more get `503` at once), and the number of open
  turns as a metric: it shows how full a pod is, and the pods can scale on it
- a [PodDisruptionBudget](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/),
  so a node drain never stops all pods at the same time
- resume a broken turn from its last saved step on the next request
  (`astream(None, config)`, see [durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution))
- tools that are safe to run twice (an idempotency key): a resumed turn runs
  the tool that was cut off again

Memory: the model runs behind the gateway, not in the pod. A turn holds only
its messages and an open HTTP call, so the pod mostly waits. The limit is
usually the model: more pods do not help when the model is busy.

## Folders

| Folder | What | Image |
|---|---|---|
| `backend/` | `graph.py` (the graph), `rules.py` (the rules in code), `claims.py` (the claims register), `checkpointer.py`, `main.py` (terminal), `server.py` (API), `data/policies.json` | `claims-backend` |
| `frontend/` | React + TypeScript (Vite): the report form, the graph's nodes live, the adjuster queue | `claims-frontend` (nginx) |
| `k8s/` | namespace `claims`, `secrets.yaml` (local default keys), Postgres, backend (2 replicas), frontend | |

`CHECKPOINT_URL` and `CLAIMS_URL` pick the store: SQLite files on the laptop,
Postgres in the cluster. Why not a SQLite file on a volume? A normal volume
attaches to one node, and SQLite locks are not safe on a network filesystem
([sqlite.org](https://www.sqlite.org/useovernet.html)).

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The graph asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `backend/.env.example`).

**1 · The graph alone (the terminal)** — you are the adjuster.

```bash
cd backend && uv sync
uv run main.py 1      # a 640 EUR windscreen - paid at once
uv run main.py        # a 1,840 EUR hit-and-run - waits for you: a(pprove) / c(hange amount) / r(eject)
uv run main.py 3      # a theft 4 days after the policy started
uv run main.py 4      # the policy had ended - even a "no" goes to a person
```

**2 · The web app on the laptop** — two terminals.

```bash
cd backend && uv run server.py                     # http://localhost:8101
cd frontend && npm install && npm run dev          # http://localhost:5181
```

**3 · In Kubernetes** — the k3d cluster from
[`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/),
created once for all examples. On Podman, write `podman` for `docker`.

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/claims-backend:1.0 backend
docker build --load -t localhost/claims-frontend:1.0 frontend
k3d image import localhost/claims-backend:1.0 localhost/claims-frontend:1.0 \
  -c langchain-agents                                                # Postgres: the nodes pull it

kubectl apply -k k8s/
kubectl -n claims port-forward svc/frontend 8090:80                   # http://localhost:8090
```

`k8s/secrets.yaml` holds the gateway's default master key and a fixed
Postgres password: local defaults, not secrets. A capped virtual key is better
(see "Budget-capped keys" in `ai-gateway/litellm/README.md`).
`host.containers.internal:24000` in `k8s/backend.yaml` is the gateway on this
Mac, seen from k3d on Podman. On Docker Desktop write `host.docker.internal`.

## What we saw

Measured on 2026-10-23 in kind (v0.33.0, Kubernetes v1.37.0, Podman, Gemma 4 E4B).
The **k3d** rows are from 2026-10-24, in the cluster of
[`0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/) (k3d v5.9.0, K3s v1.36.4):

| Test | Result |
|---|---|
| terminal: windscreen (fast track) / hit-and-run / theft | 7.0 s / 7.4 s / 8.2 s to the end or to the adjuster |
| laptop web: 4 claims | 5.2–7.8 s each · a decision 0.4–2.3 s |
| the same loss reported twice | `check_history` flags the duplicate |
| an adjuster approves 99,999 EUR | `400` — above the policy limit, the code refuses it |
| cluster: `kubectl apply -k` → both Deployments ready | 13 s |
| cluster: 4 claims, served by both replicas | 6.1–9.3 s each · a decision 0.7–3.1 s |
| **both backend pods deleted while a claim waited** | the decision went to a new pod, and the run went on from `adjuster` |
| **k3d**: the windscreen claim | fast track to the letter, 9.1 s (the model judged the damage consistent this time) |
| **k3d**: a claim to the adjuster, both pods deleted, then the decision | 5.6 s to the adjuster · new pods in 6.2 s · on a new pod `adjuster` → `settle` → `write_letter`, 2.5 s |
| images | backend 430 MB · frontend 55.7 MB |

- **A windscreen crack became "hail".** `peril: Literal[...]` alone was not
  enough. One description per value in the `Field` fixed it: 3 of 3 runs said
  "glass".
- **`json_schema` mode gave a wrong date format and once a wrong peril.**
  `method="function_calling"` was right in 2 of 2 runs. On a small local model,
  try both.
- **A dropped connection hung the run for 10 minutes** — the OpenAI client's
  default timeout is 600 s. `timeout=120, max_retries=1` makes it fail fast.
- **The adjuster's note goes into the customer's letter.** That is on purpose,
  so the UI calls the field "note for the letter". An internal note needs its
  own field.

## Clean up

```bash
kubectl delete namespace claims
```
