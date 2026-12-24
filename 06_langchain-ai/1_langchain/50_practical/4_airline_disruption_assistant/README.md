# 4 · Airline — disruption assistant

Flight **MA 412 Prague → Lisbon** of the fictional airline Moldau Air is
cancelled (crew shortage) on the morning of the flight. The passenger chats:

1. "My flight MA 412 to Lisbon today was cancelled! Booking K7XQ2P. I have a meeting in Lisbon tomorrow at 9. What can you do?"
2. "The one via Frankfurt is fine, book it."
3. "Do I get any money for this? If yes, please file the claim."

The agent finds new flights, suggests the one that fits the meeting, rebooks
**after the passenger says yes**, and files the EU261 claim. The law and the
money are plain code in `eu261.py`, never the model.

Real world: on storm days airlines rebook thousands of passengers at once
with self-service AI (American Airlines: 200,000+ travellers in severe East
Coast storms, summer 2025 — American's figure,
[reported by OAG](https://www.oag.com/blog/three-smart-ways-airlines-are-using-ai-to-improve-operations-in-august-2025)).
In August 2026
[View from the Wing](https://viewfromthewing.com/american-airlines-ai-keeps-removing-passengers-from-flights-they-run-to-the-gate-but-their-seats-are-gone/)
reported that American's AURA tool rebooks passengers **without asking** when
it predicts a missed connection. That is why this agent asks.
The compensation rules come from
[Regulation (EC) No 261/2004](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32004R0261).

## Building blocks

- 5 `@tool` functions — lesson 11
- memory with a checkpointer + `thread_id` — lesson 15
- `HumanInTheLoopMiddleware` — lesson 30. Here the human is the **customer**.

## How it runs: a web server, and a pause that is only a saved row

A chat waits for the next message, so the backend is a Kubernetes
**Deployment** with a **Service** — a web server that stays up. The agent runs
**inside** it: one function call per message, not a process per passenger.

```text
 browser ──► frontend (nginx) ──► backend ×2 ──► Postgres: the chats (checkpoints)
                                                         and the bookings
```

What happens at the consent step:

1. The agent calls `rebook_passenger`. The middleware stops the run, LangGraph
   saves it in the checkpoint store, and the HTTP response ends with a
   **"Confirm"** card. **Nothing runs after that.**
2. The passenger clicks one minute later, or three days later. **Any** replica
   loads the run by its `thread_id` (the booking reference) and continues
   with `Command(resume=…)`.
3. **Operations** in the UI lists every chat in the store and which ones wait
   for the passenger — a row each, not a process each.

Two kinds of state, both outside the pod, so 2 replicas work:

| State | Where | Why it cannot stay in the pod |
|---|---|---|
| the chat and the paused rebooking | checkpointer (`checkpointer.py`, `CHECKPOINT_URL`) | the confirm click can reach the other pod, or come after a restart |
| the bookings | the booking database (`bookings.py`, `BOOKINGS_URL`) | pod A rebooks, pod B files the claim — B must see the new flight |

On the laptop both are SQLite files. In the cluster both are Postgres. A
SQLite file on a Kubernetes volume is not enough: a normal volume attaches to
one node only, so a second pod cannot use it.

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

The wait for the passenger's consent is not a running turn. It is a saved
row, and no pod holds it: only the turns before and after it run in a pod.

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
| `backend/agent.py` | the model, the prompt, the consent gate, `REJECT_MESSAGE` | |
| `backend/main.py` | the terminal chat (`--demo` plays the 3 messages) | |
| `backend/server.py` | FastAPI: chat, confirm, history, operations | `airline-backend` |
| `backend/tools.py`, `eu261.py`, `bookings.py`, `data/` | the booking system, the law in code, the booking database | |
| `frontend/` | React + TypeScript (Vite): the chat, the confirm card, operations | `airline-frontend` (nginx) |
| `k8s/` | namespace `airline`, `secrets.yaml` (local default keys), Postgres, the backend (2 replicas), the frontend | |

## EU261 in this example

| Fact | Value | From |
|---|---|---|
| PRG → LIS great-circle distance | 2,229 km | `eu261.distance_km` |
| Band | intra-EU over 1500 km → **400 EUR** | Art. 7(1) |
| Crew shortage | not extraordinary → compensation is due | Art. 5(3) |
| Told on the day of the flight | less than 14 days → compensation is due | Art. 5(1)(c) |
| New flight via FRA lands 4.8 h late | more than 3 h → no 50 % cut | Art. 7(2) |
| Wait of 3.4 h before the new flight | meal voucher | Art. 9 |

`file_compensation_claim` computes the amount again and refuses a wrong one:
`Amount 600 EUR is wrong. EU261 says 400 EUR.` It also refuses a second claim
for the same booking. The rules are simplified for teaching. They are not
legal advice.

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The agent asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `backend/.env.example`).
The airline runs offline.

**1 · The terminal chat** — it resets the demo booking at the start.

```bash
cd backend && uv sync
uv run main.py --demo     # type y (or n) when asked to confirm the new flight
uv run main.py            # chat yourself, empty line to stop
```

**2 · The web app on the laptop** — two terminals.

```bash
cd backend && uv run server.py                     # http://localhost:8004
cd frontend && npm install && npm run dev          # http://localhost:5174
```

Try it: send messages 1 and 2, **stop the server** at the confirm card, start
it again, reload the page. The card is still there. Click it.

**3 · In Kubernetes** (the k3d cluster from [`../0_local_kubernetes`](../0_local_kubernetes/); on Podman, `podman` for `docker`):

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/airline-backend:1.0 backend
docker build --load -t localhost/airline-frontend:1.0 frontend
k3d image import localhost/airline-backend:1.0 localhost/airline-frontend:1.0 -c langchain-agents

kubectl apply -k k8s/
kubectl -n airline port-forward svc/frontend 8080:80                  # http://localhost:8080
```

The test from the lesson: at the confirm card, delete **both** backend pods.

```bash
kubectl -n airline delete pod -l app=backend
```

Kubernetes starts two new pods. Click "Yes" — a new pod continues the paused run.

## What we saw

Measured on 2026-10-23 (kind on Podman, Gemma 4 E4B). The **k3d** row is from
2026-10-24, in the cluster of [`0_local_kubernetes`](../0_local_kubernetes/):

| Test | Result |
|---|---|
| the 3 messages + consent in the terminal | 10 s |
| the same through the UI's API, in the cluster | 10–12 s, answered by **both** pods |
| both backend pods deleted at the confirm card | new pods ready in 6 s · "Yes" continued the run on a new pod |
| **k3d**: 2 messages, both pods deleted at the card, then "Yes" | card after 6 s, on both pods · new pods ready in 7.2 s · "Yes" went on, on a new pod |
| a second claim for the same booking | refused by code: `already_filed` |
| first start of the namespace | available after 29 s; each backend restarted 1–2 times until Postgres was ready |
| images | backend 430 MB · frontend 55.7 MB |

- After a "no", the model told the passenger "the system rejected the
  booking": it invented a reason. A clearer reject message was not enough.
  One prompt line fixed it (4 of 4 runs): "If rebook_passenger is rejected,
  the passenger said no: answer 'OK, your ticket stays as it is.'"
- Once, in the cluster, the model said "I have filed the claim" and **never
  called the tool**. The booking database had no claim. One prompt line fixed
  it: "A claim is filed only when file_compensation_claim returns filed: true".
  Check the database, not only the reply.
- The model reads the reject message. Write it for the model.

## Clean up

```bash
kubectl delete namespace airline
```
