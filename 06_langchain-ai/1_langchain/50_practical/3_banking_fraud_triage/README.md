# 3 · Banking — fraud alert triage

The card monitoring system of **Vltava Bank** raises alerts all night. Most
are false positives. The agent collects the evidence for each alert from five
systems, gives a **verdict as data**, and proposes the action. **Blocking a
card waits for an analyst.**

| Alert | What happened | Expected verdict |
|---|---|---|
| `ALR-1042` | SMS password reset 01:55 → new Android from NL 01:58 → card details viewed 02:03 → 1.00 EUR test payment 02:14 → 1,899 and 1,749 EUR (a gift-card shop on the risk list) | **fraud** → block (needs approval) |
| `ALR-1043` | 2,350 EUR in a Lisbon hotel. Travel notice for Portugal, her own iPhone, 3-D Secure approved in the app | **genuine** → close |
| `ALR-1044` | 3 ATM withdrawals in Sofia in 9 minutes with the **magnetic stripe**, no travel notice; the card was last used by chip at a fuel station in Ostrava | **fraud** (skimming) → block (needs approval) |
| `ALR-1045` | 1,499 EUR laptop at Alza.cz, her own iPhone in CZ, 3-D Secure approved | **genuine** → close |
| `ALR-1046` | 3 × 89 EUR to a new crypto exchange in Malta, from his own phone at home | **unclear** — he pays himself, maybe an investment scam → call him |

Real world: fraud and AML alert triage is one of the first agent jobs in
banks ([Nasdaq Verafin "Agentic Fraud Analyst"](https://verafin.com/news/nasdaq-verafin-announces-expansion-of-its-agentic-ai-workforce/),
announced June 2026;
[ServiceNow agents for ACH disputes](https://www.servicenow.com/docs/r/zurich/financial-services-operations/now-assist-for-financial-services-operations-fso/ach-agentic-ai-workflow.html);
[NatWest AI Research on fraud and dispute triage](https://arxiv.org/abs/2605.16268)). The common
shape: the agent gathers evidence and drafts the decision, a human decides.

## Building blocks

- 7 `@tool` functions: 5 read, 2 write — lesson 11
- `response_format=TriageReport` — structured output (lesson 13)
- `HumanInTheLoopMiddleware` + a checkpointer + `Command(resume=...)` — lesson 30
- `stream_mode="updates"`, printed with time stamps as an **audit trail** — lesson 12

## How it runs: a CronJob at night, a queue in the morning

The alerts come in all night, and nobody sits next to the agent at 02:00. So:

```text
 02:00  CronJob night-triage ──► one Job ──► every open alert, one run (thread) each
                                              ├ genuine → close_alert, done
                                              ├ fraud   → wants block_card → PAUSED, saved in Postgres
                                              └ the loop goes on with the next alert
 08:00  analyst ──► fraud queue (frontend + backend ×2) ──► approve / edit / reject
                                              └ the backend loads the paused run and continues it:
                                                block (or not), then the TriageReport
```

- **A pause stops one run, never the night run.** Each alert is its own
  thread. An interrupt saves that thread in the checkpoint store and the loop
  takes the next alert. The Job ends when every alert has an outcome.
- **Many questions wait at once.** In the morning the queue shows every paused
  run with its evidence and the proposed block. Each answer continues its own
  run — in any order, on any backend pod.
- **No process waits.** Between 02:00 and the answer, the pause is a row in
  Postgres. The Job pod is gone.
- **A retry is safe.** A failed alert deletes its thread and the Job exits
  with code 1. The next try skips every alert that already has an outcome.
- **"Run triage now"** in the UI creates a Job from the CronJob's template —
  the same as `kubectl create job --from=cronjob/night-triage`. The backend's
  ServiceAccount may read that one CronJob and create Jobs, nothing else.

## Folders

| Folder | What |
|---|---|
| `backend/agent.py` | `TriageReport`, the model, the agent with the approval gate |
| `backend/main.py` | the terminal: you sit next to the agent and type a / e / r |
| `backend/night_run.py` | what the CronJob runs: all open alerts, pauses are saved, exit code = the result |
| `backend/server.py` | the fraud queue API: the cases, the decisions, "run now" |
| `backend/jobs.py` | "run now": a Job from the CronJob, or a local process |
| `backend/checkpointer.py` | SQLite on the laptop, Postgres in the cluster (`CHECKPOINT_URL`) |
| `backend/tools.py`, `data/bank.json` | the 7 tools and the bank's data: 5 alerts |
| `frontend/` | React + TypeScript (Vite): the analysts' queue |
| `k8s/` | namespace `fraud`, `secrets.yaml` (local default keys), Postgres, the CronJob, the backend (2 replicas + RBAC), the frontend |

**One image, two commands**: the CronJob runs `python night_run.py`, the
backend runs `uvicorn server:app`. The same agent, the same checkpoint store.

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The agent asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `backend/.env.example`).
The bank runs offline.

**1 · The terminal** — an analyst answers at once.

```bash
cd backend && uv sync
uv run main.py              # ALR-1042 and ALR-1043 - type a / e / r at the approval
uv run main.py ALR-1044     # one alert
```

**2 · The night run and the queue on the laptop**

```bash
cd backend && uv run night_run.py                  # 5 alerts, the pauses go to checkpoints.sqlite
cd backend && uv run server.py                     # http://localhost:8003
cd frontend && npm install && npm run dev          # http://localhost:5173 - approve, edit, reject
```

**3 · In Kubernetes** (the k3d cluster from [`../0_local_kubernetes`](../0_local_kubernetes/); on Podman, `podman` for `docker`):

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/fraud-backend:1.0 backend
docker build --load -t localhost/fraud-frontend:1.0 frontend
k3d image import localhost/fraud-backend:1.0 localhost/fraud-frontend:1.0 -c langchain-agents

kubectl apply -k k8s/
kubectl -n fraud port-forward svc/frontend 8083:80                    # http://localhost:8083
```

Do not wait for 02:00: press **Run triage now**, or
`kubectl -n fraud create job --from=cronjob/night-triage night-now`.
Then `kubectl -n fraud logs -f job/<name>` shows the audit trail.

## What we saw

Measured on 2026-10-23 (kind on Podman, Gemma 4 E4B). The **k3d** row is from
2026-10-24, in the cluster of [`0_local_kubernetes`](../0_local_kubernetes/):

| Test | Result |
|---|---|
| the night run, a Job from the button | `Complete` after 61 s · 3 wait for an analyst, 2 closed |
| **k3d**: the night run, a Job from the API | `Complete` after 75 s · 3 wait for an analyst, 2 closed |
| approve `ALR-1042` in the queue | 5 s: the card is blocked, the report is written |
| edit the reason for `ALR-1044` | the card is blocked with the analyst's text |
| reject `ALR-1046` with a note ("maybe an investment scam, call him") | verdict `unclear`, next step: call the customer |
| a second night run | `Complete` in 4 s: 5 skipped, nothing done twice |
| images | backend 659 MB · frontend 55.7 MB |

- The model is not stable on `ALR-1046`: in some runs it proposes a block, in
  others it says `unclear` at once. Either way a person decides before
  anything happens to the card.
- After a **reject** ("the customer called and confirmed the payments"), the
  first prompt let the model close the alert and then **try `block_card`
  again**. One rule fixed it: "If the analyst rejects a tool call, never call
  that tool again: follow the analyst's note instead."
- Loading a saved `TriageReport` printed "Deserializing unregistered type
  agent.TriageReport … will be blocked in a future version". A checkpoint can
  carry code, so LangGraph wants each class named: `checkpointer.py` passes
  `JsonPlusSerializer(allowed_msgpack_modules=[("agent", "TriageReport")])`.
- Test the reject path, not only the approve path.

## Why `block_card` needs a human and `close_alert` does not

A wrong block leaves a real customer at a till with a dead card. A wrong
close is caught later: the report says why, and the alert can be opened again.
Put the gate where a mistake hurts a person.

## Clean up

```bash
kubectl delete namespace fraud
```
