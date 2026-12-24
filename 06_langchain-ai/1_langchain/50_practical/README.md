# 50 · LangChain in practice — five real agents

Lessons 01–30 taught the parts one by one. This lesson puts them together in
five agents that solve real problems: four industries, and one example about memory. Each one is a
**single agent**: one model, one prompt, a handful of tools, one job.
LangGraph and deep agents come later, for jobs that one agent cannot do.

Open the deck first: [`presentation/index.html`](presentation/index.html).
After each use case, a dark **"Now let's look at the code"** slide names the
folder to open.

## The five agents

| # | Industry | The agent | Building blocks (lesson) | The one new idea |
|---|---|---|---|---|
| [1](1_automotive_service_advisor/) | Automotive | Dealership **service advisor**: VIN, recalls, trouble code, booking | custom tools (11), structured output (13) | Live public data (NHTSA) + an answer **as data** |
| [2](2_ecommerce_shopping_assistant/) | E-commerce | **Shopping assistant** on the shop's own MCP server | MCP (12), custom tool (11), memory (15) | The **shop** owns the tools; the agent **remembers** |
| [3](3_banking_fraud_triage/) | Banking | **Fraud alert triage** for the bank's fraud team | tools (11), structured output (13), human-in-the-loop (30), streaming (12) | A **human approves** the risky action |
| [4](4_airline_disruption_assistant/) | Airline | **Disruption assistant** for a cancelled flight | tools (11), memory (15), human-in-the-loop (30) | **Law and money in code**; the customer gives consent |
| [5](5_personal_assistant_memory/) | Consumer apps | **Personal assistant** with many chats per user | runtime context (14), short-term memory (15), long-term memory (16), structured output (13) | **Two memories**: the chat in the checkpointer, the facts in the store |

> **The model proposes. Code and people decide.**
> The model reads, compares and writes. Plain code computes the money and the
> law. A person says yes before a card is blocked or a ticket is changed.

## Then: deploy each one, in the shape that fits it

Every agent also runs as a real application: a **backend** (the agent behind
an API), a **frontend** (React + TypeScript, served by nginx), a `Dockerfile`
for each side, and a `k8s/` folder with its own namespace. The question that
picks the Kubernetes resource is: **does the work end?**

All of them run in one cluster on your laptop. Start with
[`0_local_kubernetes`](0_local_kubernetes/): k3d (K3s with every node as a
container), 3 nodes, and Headlamp to watch it in a window.

| # | The shape of the work | Kubernetes | The UI | Where the state lives |
|---|---|---|---|---|
| 1 | one request in, one repair order out | **Job** — the backend creates one per request | form → status → repair order | requests in Postgres; the Job sends its answer back |
| 2 | a chat that waits for the next message | **Deployment + Service** (2 replicas) + the shop's MCP server | chat + cart | chats in Postgres, carts in the shop's server |
| 3 | a queue of alerts every night | **CronJob** at 02:00 + a Deployment for the morning queue | the analysts' queue: approve / edit / reject | paused runs in Postgres |
| 4 | a chat with a consent step | **Deployment + Service** (2 replicas) | chat + confirm card + operations | chats and bookings in Postgres |
| 5 | many chats per user, and facts that outlive a chat | **Deployment + Service** (2 replicas) | users, chats, chat + the Memory page | chats (checkpointer) and facts (store) in one Postgres |

Three rules hold for all five:

- **The agent is a function call, not a process per user.** A human-in-the-loop
  pause saves the run in the checkpoint store and the call ends. Nothing waits.
  The answer — a minute or three days later — loads the run and goes on.
- **State lives outside the pod.** Chats, pauses, bookings and requests go to a
  database, so any replica can answer and a restart loses nothing. On the
  laptop it is a SQLite file, in the cluster Postgres (`CHECKPOINT_URL`).
- **Settings and secrets come from outside.** The same image runs on the laptop,
  in k3d and in a real cluster.

## Run them

Every Python folder is its own `uv` project. All five ask the AI gateway for the
same model as lessons 01–30: the alias `unsloth-gemma4-e4b` on LiteLLM from the
`ai-gateway` repo (`http://localhost:24000/v1`), and the gateway sends the call to
`unsloth/gemma-4-E4B-it-qat-GGUF` in Unsloth Studio. The defaults need no `.env`
(see `.env.example` for another gateway, key or alias).

The agent in the terminal, as in the deck's code stops:

```bash
cd 1_automotive_service_advisor/agent && uv sync && uv run main.py
cd 2_ecommerce_shopping_assistant/backend && uv sync && uv run main.py --demo   # or: uv run main.py (chat)
cd 3_banking_fraud_triage/backend && uv sync && uv run main.py                  # you approve the card block
cd 4_airline_disruption_assistant/backend && uv sync && uv run main.py --demo   # you confirm the new flight
cd 5_personal_assistant_memory/backend && uv sync && uv run main.py --demo     # 3 chats: the facts carry over
```

The web app on the laptop, and the deployment: see the README of each folder.
One k3d cluster serves all five — and the four of `../../2_langgraph/50_practical`
— each example in its own namespace (`auto`, `shop`, `fraud`, `airline`, `memory`).
Create it once with [`0_local_kubernetes`](0_local_kubernetes/), and after
that only start it:

```bash
k3d cluster list                                                   # is langchain-agents there?
cd 0_local_kubernetes && k3d cluster create --config cluster.yaml  # no: create it
k3d cluster start langchain-agents                                 # yes, but 0/1 0/2: start it
```

Example 1 calls two free US government APIs (NHTSA, no key), so it needs
internet. The other four run offline on local data.

Measured on 2026-10-23 with Gemma 4 E4B on this Mac:

| # | In the terminal | Time | In kind (Podman), through the UI's API | Time |
|---|---|---|---|---|
| 1 | one customer request | 14–18 s | 2 requests = 2 parallel Jobs | 23 s |
| 2 | 5-message chat | 18–22 s | the same chat, answered by both pods | 15 s |
| 3 | 2 alerts, 1 approval | 38–42 s | the night run: 5 alerts → 3 paused, 2 closed | 61 s |
| 4 | 3-message chat, 1 consent | 10–14 s | the same chat, both pods, and both pods deleted at the consent | 10–12 s |

The cluster tests again on 2026-10-24, in k3d (one run each): 2 parallel Jobs
29 s · the 5-message chat 15 s · the night run 75 s (3 paused, 2 closed) ·
both airline pods deleted at the consent, then "Yes": 17 s for the whole test.
All 8 examples of both practical lessons together: 46 pods, about 5.3 GB.

Example 5, on 2026-10-30: the terminal demo (6 messages in 4 chats, 2 model
calls each) 19–23 s · 21 API checks in k3d 20 s, answered by both pods · both
backend pods deleted, every chat and fact still there.

## What the small local model taught us

Every fix below is one line, and every one was found by running the code.

- **It called the same tools twice** (example 1). Fix: "Call each tool only once."
- **It printed its own thinking as the reply** (example 2). Fix: "Talk to the shopper directly."
- **After a "reject", it tried the same action again** (example 3). Fix: "If the analyst rejects a tool call, never call that tool again."
- **After a "no", it said there was "a system issue"** (example 4). Fix: the prompt says what to answer: "OK, your ticket stays as it is."
- **It said "I have filed the claim" and never called the tool** (example 4, in the cluster). Fix: "A claim is filed only when file_compensation_claim returns filed: true". Check the database, not only the reply.
- **A schema field without a default failed validation** (example 1). LangChain sent the error back and the model fixed it on the next try.
- **A new car came back as "delete the old one" and nothing else** (example 5). Fix: "a saved fact has a new value … Use one update, not a delete and an add."
- **It said "I've noted that" before anything was saved** (example 5): the reply comes before the memory manager. Fix: "Never talk about your memory." Rare after the fix, not zero.

## What the deployment taught us

- **Two parallel Jobs booked the same workshop slot** (example 1). Each Job had its own copy of the calendar. Parallel work needs one shared system of record.
- **One cart per process was fine in the terminal and wrong on the web** (example 2). The shopper id now comes from code, in a header.
- **A saved `TriageReport` printed a deserialization warning** (example 3). A checkpoint can carry code, so the checkpointer names the classes it may load.
- **The SQLite store and the Postgres store differ on an update** (example 5). SQLite replaces the row and gives it a new `created_at`, Postgres keeps it. The app keeps its own `learned_at` in the value.

## Exercises

Build one more with the same recipe:

- **Insurance** — first notice of loss (FNOL): a driver describes a crash,
  the agent checks the policy and coverage, returns a `Claim`, and a human
  approves any payout.
- **IT helpdesk** — level 1: unlock an account, reset MFA, request software.
  Reading is free; every change needs an approval.
- **Telecom** — change a mobile plan: compare plans in code, the customer confirms.
