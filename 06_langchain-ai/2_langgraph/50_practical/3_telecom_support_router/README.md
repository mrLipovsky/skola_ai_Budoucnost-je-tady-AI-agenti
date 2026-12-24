# 3 · Telecom — a support desk with a router

Jana, a customer of Snezka Mobile (a fictional operator), is logged in to the
support chat. In 5 messages she moves through 4 teams:

| She writes | The router sends it to |
|---|---|
| Why is my October bill 63 EUR? It is normally 15. | billing |
| I did not know Switzerland is not in the EU. Can you do anything about it? | billing |
| Also, since this morning I have no mobile data at home in Brno. | tech |
| Is there a cheaper or better plan for me? | sales |
| OK, thanks. I want to talk to a person about my contract. | human (a ticket), then a person answers in the chat |

One chat, one memory: tech knows what billing said, and every message can go
to a different server pod.

The last message hands the chat to a person. The run stops and waits, and the
**staff inbox** (a second view of the UI) shows it. A colleague answers there,
and the answer comes into Jana's chat. Until the colleague closes the
hand-over, Jana's next messages go straight to the person, not to the router.

Real world: Vodafone's assistant SuperTOBi "will automatically transfer a
question it can't answer to a person that can"
([Vodafone, 2024-07-04](https://www.vodafone.com/news/technology/meet-super-tobi-vodafone-s-new-generative-ai-virtual-assistant-now-serving-customers-in-multiple-countries)).
The roaming bill is real too: "roam like at home" covers the EU, the EEA,
Moldova and Ukraine — "other countries are not covered", so Switzerland is
charged ([Your Europe](https://europa.eu/youreurope/citizens/consumers/internet-telecoms/mobile-roaming-costs/index_en.htm)).

## The graph

```text
             ┌─ billing ─┐   a LangChain agent: invoice, roaming, credit
router ──────┼─ tech ────┼── check ── END     the reply must match the CRM -
(the model   ├─ sales ───┘     │               else back to the team, once
 picks one)  │      ▲──────────┘
             └─ human ── staff ── END          human: a ticket (code). staff: interrupt -
START ── with a person ──┘                     a person answers from the staff inbox
```

| Node | Who | What |
|---|---|---|
| `router` | model | `Route(department, reason)` for the **last** message; the earlier turns only help to understand it |
| `billing`, `tech`, `sales` | a `create_agent` each | each team sees **only its own tools** — billing cannot reset a line |
| `human` | code | a ticket in the CRM, and `with_person = True`: "A colleague will answer you here in this chat" |
| `staff` | a person | `interrupt()`: the run is saved in the checkpointer and stops. The staff inbox resumes it with `Command(resume={"text", "close"})`. `close` sets `with_person = False`: the next message goes to the router again |
| `check` | code | a reply that says a credit was applied, while `credit_account` gave no credit in this turn, is taken back (an old credit in the CRM does not count). The team gets one more try with a note; then the customer gets an honest reply and a ticket |

The rules with money are in code (`tools.py`): a goodwill credit is at most
10 EUR and only once; the roaming price; the cheapest plan that fits the use
of the last 3 months.

**Who is the customer?** The login says it, not the model. The UI sends it as
the `X-Customer-Id` header (a real app: the session cookie or a JWT), the
backend puts it into `config["configurable"]["customer_id"]`, and every tool
reads it from its `config: RunnableConfig` parameter. The model never sees
that parameter, so it cannot ask for another customer's bill.

## Building blocks

- `create_agent` inside a graph node — an agent as a subgraph
- `add_conditional_edges` — the router, and the check loop
- `RemoveMessage` — take a reply back out of the chat
- `interrupt()` and `Command(resume=...)` — a person answers in the chat; a conditional edge from `START` skips the router while the chat is with a person
- `config: RunnableConfig` in a `@tool` — data from the login, hidden from the model
- `astream(..., subgraphs=True)` — the tool calls inside the agent, live in the UI
- a checkpointer: one thread per customer (`thread_id = chat-C-1001`)

## How it runs: a Deployment with the graph inside

Customers chat at any time — a web server that never ends, a Kubernetes
**Deployment** with 2 replicas. The chat and the CRM live in Postgres, so any
replica answers any message.

```text
 browser ──► frontend (nginx) ──► backend × 2 ──► Postgres  (the chats, the CRM)
                                   the graph  ──► the model
```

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
| `backend/` | `graph.py` (router, teams, check), `tools.py` (the teams' tools), `crm.py` (credits, resets, tickets), `checkpointer.py`, `main.py` (terminal), `server.py` (API), `data/telecom.json` (3 customers) | `telecom-backend` |
| `frontend/` | React + TypeScript (Vite): log in as a customer, the chat with each route and tool call, the CRM, and the staff inbox (`Staff.tsx`) | `telecom-frontend` (nginx) |
| `k8s/` | namespace `telecom`, `secrets.yaml` (local default keys), Postgres, backend (2 replicas), frontend | |

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The graph asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `backend/.env.example`).

**1 · The graph alone (the terminal)** — you are the logged-in customer.

```bash
cd backend && uv sync
uv run main.py --demo     # Jana: the 5 messages above
uv run main.py C-1003     # chat as Eva - her data stopped yesterday
uv run main.py C-1002     # chat as Pavel - he pays for more than he uses
```

A hand-over makes you the colleague too: answer after `STAFF:`, and end the
answer with `/close` to give the chat back to the router.

**2 · The web app on the laptop** — two terminals.

```bash
cd backend && uv run server.py                     # http://localhost:8103
cd frontend && npm install && npm run dev          # http://localhost:5183
```

**The staff inbox.** Open the app in a second window and click **Staff inbox**
(or go to `/#staff`). Log in as a customer in the first window and write "I
want to talk to a person". The chat shows up in the inbox, marked "waits for
you". Answer it: **Send** keeps the chat with you, **Send and close** gives it
back to the agents. The customer's window asks for new messages every 3 s and
shows the answer. A waiting chat is not a waiting pod: the run is in the
checkpoint store, so the answer can come to the other pod, also days later.
In a real app only a logged-in employee can open `/api/staff` (not built here).

**3 · In Kubernetes** — the k3d cluster from
[`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/),
created once for all examples. On Podman, write `podman` for `docker`.

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/telecom-backend:1.0 backend
docker build --load -t localhost/telecom-frontend:1.0 frontend
k3d image import localhost/telecom-backend:1.0 localhost/telecom-frontend:1.0 \
  -c langchain-agents                                                # Postgres: the nodes pull it

kubectl apply -k k8s/
kubectl -n telecom port-forward svc/frontend 8092:80                  # http://localhost:8092
```

## What we saw

Measured on 2026-10-23 in kind (v0.33.0, Kubernetes v1.37.0, Podman, Gemma 4 E4B).
The **k3d** row is from 2026-10-24, in the cluster of
[`0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/) (k3d v5.9.0, K3s v1.36.4):

| Test | Result |
|---|---|
| terminal: the 5-message demo, 3 runs after the fixes | 15 of 15 routes right · 21–26 s per chat |
| cluster: 5 chats (3 × the demo, 2 × the credit chat) | 21 of 21 routes right · 0.6–7.1 s per message |
| cluster: one chat, message after message | answered by both pods, one memory |
| cluster: **both backend pods deleted** in the middle of a chat | new pods ready after 3 s; the next message was answered with the whole chat |
| **k3d**: the demo, both backend pods deleted after message 2 | 5 of 5 routes right · 3.1–5.2 s per message · new pods in 6.5 s, the chat went on |
| "Please give me 30 EUR back" after a 10 EUR credit | the model said no by itself; the code says no too (30 EUR → refused, a 2nd credit → refused) |
| no login (`X-Customer-Id` missing) | `401` |
| **k3d**, 2026-10-25: a hand-over | the customer's chat on pod A, the inbox and the staff answer on pod B; the customer saw the answer |
| a 2nd customer message while the person has not answered yet | the old wait is replaced by a new one; one staff answer resumes it. A 2nd answer → `409` |
| images | backend 430 MB · frontend 55.7 MB |

- **The model said "I have applied a 10 EUR credit" and called no tool.** The
  CRM had no credit (1 of the 2 cluster chats before the check existed). A
  prompt cannot stop this, so the graph checks it: the `check` node compares the reply with the CRM. A test
  with a fake false reply: the reply was taken back, the team called
  `credit_account` on its second try, and neither the false reply nor the note
  stayed in the chat.
- **Billing asked for the invoice of `2023-10`.** The model does not know
  today's date. "Today is 2026-10-23" in the prompt fixed it.
- **Sales said the bigger plan "saves 7 EUR"** — the tool returned
  `saves_eur_per_month: -7.0`. Now the tool returns a sentence written by code:
  "Snezka 10 GB is too small for this use. Snezka 25 GB costs 7.00 EUR MORE per
  month."
- **The router sent "Can you do anything about it?" to a person.** The
  description of `human` said "complains". Now it says: only when the customer
  asks for a person or wants to cancel. 15 of 15 right after the change.
- **Once, a tech reply was the model's own notes** ("The user is reporting no
  mobile data ... 1. Check for an outage"), not an answer. A known habit of
  this small model. Not fixed.

## Clean up

```bash
kubectl delete namespace telecom
```
