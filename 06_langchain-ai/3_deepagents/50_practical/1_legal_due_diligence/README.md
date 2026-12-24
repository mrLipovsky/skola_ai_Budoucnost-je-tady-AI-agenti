# 1 · Legal — due diligence on a data room

Morava Capital Partners (a fictional private equity fund) wants to buy
**Pragosoft a.s.**, a Prague software company. Before it signs, its lawyers
must read every contract in the target's **data room** and answer one
question: what in these contracts can hurt the buyer *because of this deal*?

The agent reads the 8 contracts and writes a memo for the deal team. Code
checks every quote, and code writes the list of consents to get before closing.

| Contract | What is hidden in it | Expected |
|---|---|---|
| `CUS-01` Bohemia Retail, 1.2 M EUR/year | 14.2: the customer may leave after a change of control | **high** → consent |
| `CUS-02` Danube Bank, 0.8 M EUR/year | 14.2: a change of control "is deemed an assignment", which needs consent · 11.4: unlimited liability for data protection · 13.1: the bank may leave with 6 months' notice | **high** → consent |
| `CUS-03` Tatra Foods | 3.2: renews unless cancelled 90 days before | low |
| `SUP-01` CloudNine Hosting | 4.1: all hosting with them only · 4.3 and 4.4: 400,000 EUR a year until 2028, also after an early exit | medium |
| `LIC-01` GeoCore maps licence | 9.3: the licence **ends by itself** on a change of control | **high** → consent |
| `EMP-01` the CTO | 8.1: 2 × salary if he leaves within 12 months of the deal | medium, a payment, not a consent |
| `NDA-01` Kepler Analytics | nothing | clean |
| `RES-01` Alpen Partners, a reseller | 5.4: Pragosoft **"and its Affiliates"** may not sell retail analytics in Germany, Austria and Switzerland. After closing, the buyer's own companies there are Affiliates | **high** |

`DR-2` (Labe Robotics, 3 contracts) is a small data room, for a quick run.

Real world: law firms buy AI for exactly this job. Harvey describes its
Vault product as a tool for "bulk extractions of key provisions" in a data
room: change-of-control, assignment, exclusivity, termination
([Harvey](https://www.harvey.ai/blog/data-room-due-diligence), a vendor
blog). The risk is just as real. In
[Mata v. Avianca](https://en.wikipedia.org/wiki/Mata_v._Avianca,_Inc.)
(S.D.N.Y., 22 June 2023), a court fined two lawyers and their firm
5,000 USD for a brief with cases and quotes that ChatGPT made up. The court
said that using AI is not the problem. The lawyers must check what they file.
So in this example **the model gives the words, and code finds them in the
contract**.

## The agents — a deep agent with a sub-agent per contract

```text
               ┌─ task ─► contract-reviewer  reads DEAL.md + CUS-01 ─► ContractReview (JSON)
 lead agent ───┼─ task ─► contract-reviewer  reads DEAL.md + CUS-02 ─► ContractReview
 (the index    │   ...         one context window per contract, all at the same time
  of 8 files)  └─ task ─► contract-reviewer  reads DEAL.md + RES-01 ─► ContractReview
      │
      └──► Memo (summary, blockers, next steps)  ──►  code: quotes → clauses, consents, risk
```

| Who | Sees | Does |
|---|---|---|
| lead agent (`create_deep_agent`) | the index and the deal, then 8 short JSON reviews | one `task` per contract, then the `Memo` |
| `contract-reviewer` (a `SubAgent`) | `DEAL.md` and **one** contract | returns a `ContractReview`: each flag with its kind, quote, risk and why |
| code (`checks.py`) | the reviews and the contracts | finds each quote and reads its clause number. A quote it cannot find is shown with ⚑ and never counts. It writes the consent list and the risk of each contract |
| code (`main.py`) | the index and the reviews | a contract with no review? The lead gets one more try |

**Why a sub-agent per contract — context isolation.** Eight contracts in one
prompt is about 10,000 words. Every clause then competes with every other
clause for the model's attention. Here each reviewer sees one contract, and
the lead sees 8 summaries. The data room can grow to 80 contracts, and no
context window gets bigger.

## Building blocks

- `create_deep_agent(subagents=[...])` and the `task` tool — lesson 7
- `response_format` on a **sub-agent**: its JSON becomes the `task` tool's result
- `response_format=ToolStrategy(Memo)` on the lead
- `CompositeBackend`: `/dataroom/` is a `FilesystemBackend` on a disk, the rest is the run's state — lesson 4
- `permissions`: the lead may **not read** `/dataroom/**`, so it must delegate. A reviewer may read, and may **write nothing**
- `HarnessProfile`: removes `execute` and the general-purpose sub-agent, because this job does not need them. Fewer tools leave fewer ways for a small model to go wrong
- `stream(..., subgraphs=True, version="v2")`: each part says which agent (`ns`) it comes from. This is how the UI shows each reviewer live

## How it runs: one Kubernetes Job per data room

The work **ends**: one data room in, one memo out. So the agent is a program
that starts, works and exits — a Kubernetes **Job**. It takes 1 to 3
minutes, so the Job tells the backend what it does while it works.

```text
 browser ──► frontend (nginx) ──► backend ×2 ── creates ──► Job dd-reviewer-xxxxx
    ▲                              │  ▲  ▲  ▲                 │ lead + 8 reviewers
    └─── polls every 2 s ──────────┘  │  │  └─ GET contracts ─┤ (token)
                                      │  └──── POST progress ─┤ each delegation, each review
                                      └─────── POST the memo ─┘ then exit 0
```

1. The UI asks the backend to review `DR-1`.
2. The backend creates a Job from `k8s/agent-job.yaml` with `DATAROOM_ID`,
   `INPUT_URL`, `PROGRESS_URL`, `RESULT_URL` and a one-time `RESULT_TOKEN`.
3. The Job fetches the contracts and copies them into an `emptyDir`. The
   agents see them as `/dataroom/`. The pod's root filesystem is read-only.
4. Each delegation and each finished review goes to `PROGRESS_URL`. The UI
   lights up one box per contract.
5. The memo goes to `RESULT_URL`. The Job exits with code 0. A crash gives
   exit code 1, and the Job starts a new pod once (`backoffLimit: 1`).

## Folders

| Folder | What | Image |
|---|---|---|
| `agent/` | `review.py` (the agents and their schemas), `checks.py` (what code decides), `main.py` (the run, the progress, the result), `model.py` (the gateway alias), `expected.json` (the planted flags, for the terminal score) | `dd-reviewer` (the Job) |
| `backend/` | FastAPI, **no model inside**: `server.py` (API), `jobs.py` (Job or local process), `store.py` (reviews in SQLite or Postgres), `datarooms.py` and `data/` (2 data rooms, 11 contracts) | `dd-backend` |
| `frontend/` | React + TypeScript (Vite): the data rooms, the live progress, the memo, the flags, and each contract with the clause that code found | `dd-frontend` (nginx) |
| `k8s/` | namespace `legal`, `secrets.yaml` (local default keys), Postgres, RBAC, backend, frontend, `agent-job.yaml` (the Job template), `agent-settings.yaml` (gateway URL, model alias) | |

## Run it

You need the AI gateway and the 26B model. The gateway is LiteLLM from the
`ai-gateway` repo: `cd litellm && podman compose up -d` there, on
`http://localhost:24000`. The agent asks it for the alias
`unsloth-gemma4-26b`, and Unsloth Studio loads
`unsloth/gemma-4-26B-A4B-it-qat-GGUF` on the first call. Another gateway or
alias: set `LITELLM_BASE_URL`, `LITELLM_API_KEY` and `DEEPAGENTS_MODEL`
(see `agent/.env.example`).

**1 · The agent alone (the terminal)**

```bash
cd agent && uv sync
uv run main.py DR-2      # 3 contracts, about 1 minute
uv run main.py           # DR-1: 8 contracts, about 2 minutes
```

At the end it prints how many of the planted red flags it found.

**2 · The web app on the laptop** — two terminals. Here a "Job" is a local process.

```bash
cd backend && uv sync && uv run server.py          # http://localhost:8111
cd frontend && npm install && npm run dev          # http://localhost:5191
```

**3 · In Kubernetes** — the k3d cluster from
[`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/),
created once for all examples. On Podman, write `podman` for `docker`.

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/dd-reviewer:1.0 agent
docker build --load -t localhost/dd-backend:1.0 backend
docker build --load -t localhost/dd-frontend:1.0 frontend
k3d image import localhost/dd-reviewer:1.0 localhost/dd-backend:1.0 \
  localhost/dd-frontend:1.0 -c langchain-agents                      # Postgres: the nodes pull it

kubectl apply -k k8s/
kubectl -n legal port-forward svc/frontend 8094:80                    # http://localhost:8094
```

`k8s/secrets.yaml` holds the gateway's default master key and a fixed
Postgres password: local defaults, not secrets. A capped virtual key is better
(see "Budget-capped keys" in `ai-gateway/litellm/README.md`).
`host.containers.internal:24000` in `k8s/agent-settings.yaml` is the gateway
on this Mac, seen from k3d on Podman. The gateway listens only on
`127.0.0.1`, and a pod still reaches it this way. On Docker Desktop, write
`host.docker.internal`.

Watch the Jobs while you review: `kubectl -n legal get jobs,pods -w`.

## What we saw

Measured on 2026-10-24 on this Mac with Gemma 4 26B-A4B (Unsloth Studio,
through LiteLLM and then through the AI gateway), deepagents 0.7.32, LangGraph 1.2.17, in the k3d cluster of
[`0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/)
(k3d v5.9.0, K3s v1.36.4, Podman):

| Test | Result |
|---|---|
| terminal: DR-2 (3 contracts) | 3 of 3 planted flags · 57 s |
| terminal: DR-1 (8 contracts), 5 runs after the fixes | 10, 11, 10, 10 and 10 of 11 planted flags · 123–217 s. The miss: the low-risk renewal in CUS-01 (14.1) |
| laptop web: DR-2 | 49.5 s, the 3 boxes lit up one by one |
| **k3d**: DR-1 and DR-2 at once | 2 Jobs in parallel · DR-1 10 of 11, 152 s · DR-2 3 of 3, 138 s · no ⚑ |
| **k3d**: the Job's pod deleted after 2 of 8 reviews | the pod was gone after 1 s, a new pod did the whole data room again · the memo after 267 s |
| the Job's endpoints with a wrong token | `403` |
| images | reviewer 460 MB · backend 519 MB · frontend 55.7 MB |

- **No plan, because there was no plan tool.** The prompt asked the lead to
  call `write_todos` first (2 runs), and both times it sent all 8 `task` calls
  at once. The reason: deepagents 0.7.32 no longer adds `write_todos` by
  itself, only through `TodoListMiddleware`. For this job the data room index
  *is* the plan, so the example has no plan tool, and the UI draws one box
  per file of the index. Example 2 adds `TodoListMiddleware`, because there
  the next step is not known before.
- **A reviewer came back empty** in 3 of 6 full DR-1 runs:
  `finish_reason=length`, no content. In the first run it happened 3 times in
  a row for CUS-03, the lead returned no memo, and the run crashed. The
  gateway's spend log showed why: such a reply uses the WHOLE `max_tokens`.
  The model loops while it thinks. Every reply that ended by itself stayed
  below about 7,800 tokens. A budget of 32,768 only made a loop slower (95 s
  instead of about 25 s), so the alias keeps 8192. The fixes, in code:
  `retry_runaway` (`model.py`) gives a looped reply one more try at
  temperature 0.7, `main.py` checks that every contract has a review and
  sends the lead back once, and a run with no memo still sends the table
  that code checked.
- **The option vesting of a manager asked for "a consent".** The kind
  `change_of_control` covered two different things. Now
  `change_of_control_payment` is a kind of its own, and only a real consent
  goes to the list.
- **A deleted pod worked on.** The agent is PID 1 in its container, and PID 1
  ignores `SIGTERM` unless it sets a handler. The old pod used its 30 s
  grace period to finish DR-2 and sent its memo, while the Job's new pod
  started again. Then the second memo overwrote the first. Two fixes: a
  `SIGTERM` handler in `main.py` (`os._exit`, because `sys.exit` waits for
  the model calls in the reviewers' threads), and the backend keeps the first
  memo only.
- **The model wrote a different risk for the same clause.** Elbe's
  change of control (DR-2, 7.2) was "high" in 1 run and "medium" in 2. The
  consent list did not change, because code makes it from the kind and the
  clause.

## Clean up

```bash
kubectl delete namespace legal
```
