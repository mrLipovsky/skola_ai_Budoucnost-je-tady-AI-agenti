# 1 · Automotive — dealership service advisor

A customer writes to the service desk of a car dealer:

> My Tiguan (VIN 3VV2B7AX8KM123456) has the check engine light on and my code
> reader shows P0420. Is it safe to drive? Can I bring it in next week? And
> please check if there is any recall on my car.

The agent decodes the VIN, finds the **open** recalls for this exact car,
explains the trouble code, books the first free slot with the recall work in
the same visit, and returns a **repair order as data** for the dealer system.

Real world: dealers buy this as "AI service agents"
([BizzyCar Service Engine](https://www.bizzycar.com/blog/bizzycar-at-nada-2026-service-engine-launch-dealer-conversations-and-whats-next),
NADA Show 2026;
[Frontdesk](https://www.myaifrontdesk.com/ai-car-dealership-phone-system/service-department);
[Matador](https://matador.ai/call-ai)). Recall work is paid by the manufacturer,
so a booking that adds open recalls is extra revenue for the dealer.

## Building blocks

- `@tool` functions — lesson 11
- `create_agent(..., response_format=RepairOrder)` — structured output on an agent (lesson 13)
- `agent.stream(stream_mode="updates")` — see each step (lesson 12)

## How it runs: one Kubernetes Job per request

The work **ends**: one request in, one repair order out. So the agent is a
program that starts, answers and exits — a Kubernetes **Job**. The web app
never runs the agent itself. It hands each request to a new Job.

```text
 browser ──► frontend (nginx) ──► backend ──── creates ───► Job service-advisor-xxxxx
    ▲                               │  ▲                        │ the agent, once
    └──── polls the status ─────────┘  └── POST the RepairOrder ┘ then exit 0
```

1. The UI sends the customer's text to the backend.
2. The backend creates a Job from `k8s/agent-job.yaml` with three env values:
   `CUSTOMER_REQUEST`, `RESULT_URL` and a one-time `RESULT_TOKEN`.
3. The Job runs `agent/main.py` once. It sends the `RepairOrder` to
   `RESULT_URL` with the token, and exits with code 0. A crash → exit code 1 →
   the Job starts a new pod (`backoffLimit: 2`).
4. The UI asks for the status every 2 s: Job starting → agent working → repair
   order ready (or failed, with the number of failed pods).

## Folders

| Folder | What | Image |
|---|---|---|
| `agent/` | the agent: `main.py`, `tools.py`, `data/` — the same code as a terminal script | `service-advisor` (the Job) |
| `backend/` | FastAPI, **no model inside**: `server.py` (API), `jobs.py` (Job or local process), `store.py` (requests in SQLite / Postgres) | `service-desk-backend` |
| `frontend/` | React + TypeScript (Vite): the request form, the status, the repair order | `service-desk-frontend` (nginx) |
| `k8s/` | namespace `auto`, `secrets.yaml` (local default keys), Postgres, RBAC, backend, frontend, and `agent-job.yaml` — the Job template | |

`k8s/rbac.yaml` gives the backend its own ServiceAccount. It may create, read
and delete Jobs in its namespace — nothing else. `kustomization.yaml` puts
`agent-job.yaml` into a ConfigMap that is mounted into the backend, so you
change the Job (memory, deadline, image) without a new backend image.

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The agent asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `agent/.env.example`).
Example 1 calls two free NHTSA APIs, so it needs internet.

**1 · The agent alone (the terminal)**

```bash
cd agent && uv sync && uv run main.py
```

**2 · The web app on the laptop** — three terminals. Here a "Job" is a local process.

```bash
cd backend && uv sync && uv run server.py          # http://localhost:8001
cd frontend && npm install && npm run dev          # http://localhost:5171
```

**3 · In Kubernetes** — the k3d cluster from
[`../0_local_kubernetes`](../0_local_kubernetes/), created once for all
examples. On Podman, write `podman` for `docker`.

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/service-advisor:1.0 agent
docker build --load -t localhost/service-desk-backend:1.0 backend
docker build --load -t localhost/service-desk-frontend:1.0 frontend
k3d image import localhost/service-advisor:1.0 localhost/service-desk-backend:1.0 \
  localhost/service-desk-frontend:1.0 -c langchain-agents     # Postgres: the nodes pull it

kubectl apply -k k8s/
kubectl -n auto port-forward svc/frontend 8081:80                     # http://localhost:8081
```

Watch the Jobs while you send requests: `kubectl -n auto get jobs,pods -w`.
One Job by hand, without the UI: `kubectl -n auto create -f k8s/agent-job.yaml`
(the agent answers its default request; read it with `kubectl -n auto logs job/<name>`).

`k8s/secrets.yaml` holds the gateway's default master key and a fixed
Postgres password: local defaults, not secrets. A capped virtual key is better
(see "Budget-capped keys" in `ai-gateway/litellm/README.md`).
`host.containers.internal:24000` in `k8s/agent-settings.yaml` is the gateway
on this Mac, seen from k3d on Podman. On Docker Desktop write `host.docker.internal`.

## What we saw

Measured on 2026-10-23 in kind (v0.33.0, Kubernetes v1.37.0, Podman, Gemma 4 E4B).
The **k3d** row is from 2026-10-24, in the cluster of
[`0_local_kubernetes`](../0_local_kubernetes/) (k3d v5.9.0, K3s v1.36.4):

| Test | Result |
|---|---|
| `uv run server.py` + a request (the "Job" is a local process) | repair order back after 18 s |
| 2 requests at once in the cluster | 2 Jobs in parallel, both `done` after 23 s |
| **k3d**: 2 requests at once | 2 Jobs in parallel (28 s and 30 s), both `done` after 29 s; both booked `2026-10-26T07:30` again |
| a wrong model URL (port 9999) | the UI counted 1, 2, 3 failed pods, then `failed` after 40 s |
| a result with a wrong token | `403 Wrong result token` |
| images | agent 367 MB · backend 518 MB · frontend 55.7 MB |

- **Two Jobs booked the same slot** (`2026-10-26T07:30`). Each Job has its own
  copy of the workshop calendar (`BOOKED` in `tools.py`). Parallel Jobs need
  one shared calendar: the dealer system's API, which refuses a slot that is
  taken. The same rule as in examples 2–4: **state lives outside the pod.**
- The model asked for 3 tools **in one step** (parallel tool calls).
- The first prompt let it call every lookup tool twice. One line fixed it:
  "Call each tool only once."
- `appointment_slot: str | None` had no default, so the first `RepairOrder`
  failed validation. LangChain sent the error back to the model, and the next
  try was valid. The fields have a default now.

## Clean up

```bash
kubectl delete namespace auto
```
