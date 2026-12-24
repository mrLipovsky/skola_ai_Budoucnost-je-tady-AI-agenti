# 2 · HR — CV screening for one job opening

A recruiter at Pilsen Robotics (a fictional company) clicks **Screen 6 CVs**
for the opening "Senior Python Engineer". The graph reads every CV **at the
same time**, checks each requirement with a quote from the CV as proof,
ranks the candidates and writes a note for the hiring manager. The recruiter
gets a shortlist of 3 — with the names, which the model never saw.

Real world: the EU AI Act lists AI "to analyse and filter job applications,
and to evaluate candidates" as **high-risk**
([Annex III, point 4(a)](https://artificialintelligenceact.eu/annex/3/)). So this
example keeps the hard parts in code: the personal data is removed before the
model reads a CV, every "yes" needs a quote that is really in the CV, the years
are counted by code, and nobody is rejected by the machine — a person decides
who is invited.

## The graph — map-reduce with `Send`

```text
                 ┌─ screen_cv (CV 1) ─┐
load ── fan_out ─┼─ screen_cv (CV 2) ─┼─ rank ── write_summary
                 └─ screen_cv (CV n) ─┘
                   one branch per CV, all at the same time
```

| Node | Who | What |
|---|---|---|
| `load` | code | the opening and its CVs. The lines `Name`, `Email`, `Phone`, `Born`, `Nationality`, `Marital status`, `Photo` are removed **in code** |
| `fan_out` | code | `Send("screen_cv", ...)` once per CV |
| `screen_cv` | model + code | the model checks each requirement and quotes its proof. The code keeps a "yes" only if the quote is in the CV and not in the candidate's own SUMMARY. For "5 years of Python" the code numbers the jobs (J1, J2 ...), the model picks the jobs, the code adds up the years |
| `rank` | code | must-have = 2 points, nice-to-have = 1. Qualified = every must-have met. Shortlist = the top 3 qualified |
| `write_summary` | model | a short note for the hiring manager |

## Building blocks

- `Send` — one branch per item, decided at run time (map)
- `Annotated[list, operator.add]` — a reducer that collects the branches (reduce)
- `config={"max_concurrency": 4}` — how many branches call the model at once
- `RetryPolicy` on a node — a bad model reply fails one branch, not the run
- no checkpointer: the run is short, and a failed Job simply runs again

## How it runs: one Kubernetes Job per opening

The work **ends**: one opening in, one shortlist out. So the screener is a
program that starts, works and exits — a Kubernetes **Job**. The web server
never runs the graph. It starts a Job per screening and waits for the answer.

```text
 browser ──► frontend (nginx) ──► backend ──── creates ───► Job cv-screener-xxxxx
    ▲                              │  ▲  ▲                    │
    └──── polls the status ────────┘  │  └─ GET the CVs ──────┤ (token)
                                      └──── POST the shortlist┘ (token), then exit 0
```

1. The UI asks the backend to screen opening `OPN-101`.
2. The backend creates a Job from `k8s/agent-job.yaml` with `OPENING_ID`,
   `INPUT_URL`, `PROGRESS_URL`, `RESULT_URL` and a one-time `RESULT_TOKEN`.
3. The Job fetches the CVs from `INPUT_URL` — the CVs never sit in the Job's
   env or image — screens them, POSTs the result and exits with code 0.
   After each finished step it POSTs the step to `PROGRESS_URL`, so the UI
   draws the graph live: one `screen_cv` node per CV lights up as it finishes.
   A crash → exit code 1 → the Job starts a new pod (`backoffLimit: 2`).
4. The backend adds the names back from the hiring system (`ats.py`), **after**
   the ranking.

## Folders

| Folder | What | Image |
|---|---|---|
| `agent/` | the screener: `graph.py`, `main.py` — the same code in the terminal and in the Job | `cv-screener` (the Job) |
| `backend/` | FastAPI, **no model inside**: `server.py` (API), `jobs.py` (Job or local process), `store.py` (screenings in SQLite / Postgres), `ats.py` (the hiring system stand-in), `data/` (2 openings, 10 CVs) | `hr-backend` |
| `frontend/` | React + TypeScript (Vite): the openings, the status, the ranking with the proof for each cell | `hr-frontend` (nginx) |
| `k8s/` | namespace `hr`, `secrets.yaml` (local default keys), Postgres, RBAC, backend, frontend, `agent-job.yaml` (the Job template), `agent-settings.yaml` (model, `MAX_CONCURRENCY`) | |

`k8s/rbac.yaml` gives the backend its own ServiceAccount. It may create, read
and delete Jobs in its namespace — nothing else. The backend has no model key:
only the Job calls the model.

## Run it

You need the AI gateway: LiteLLM from the `ai-gateway` repo
(`cd litellm && podman compose up -d` there, on `http://localhost:24000`).
The graph asks it for the alias `unsloth-gemma4-e4b`, and the gateway sends
the call to Unsloth Studio. Another gateway, key or alias: set
`LITELLM_BASE_URL`, `LITELLM_API_KEY` and `MODEL_NAME` (see `agent/.env.example`).

**1 · The screener alone (the terminal)**

```bash
cd agent && uv sync
uv run main.py                          # OPN-101: 6 CVs
uv run main.py OPN-102                  # OPN-102: 4 CVs
MAX_CONCURRENCY=1 uv run main.py        # one CV at a time - compare the time
```

**2 · The web app on the laptop** — two terminals. Here a "Job" is a local process.

```bash
cd backend && uv sync && uv run server.py          # http://localhost:8102
cd frontend && npm install && npm run dev          # http://localhost:5182
```

**3 · In Kubernetes** — the k3d cluster from
[`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/),
created once for all examples. On Podman, write `podman` for `docker`.

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/cv-screener:1.0 agent
docker build --load -t localhost/hr-backend:1.0 backend
docker build --load -t localhost/hr-frontend:1.0 frontend
k3d image import localhost/cv-screener:1.0 localhost/hr-backend:1.0 \
  localhost/hr-frontend:1.0 -c langchain-agents                      # Postgres: the nodes pull it

kubectl apply -k k8s/
kubectl -n hr port-forward svc/frontend 8091:80                       # http://localhost:8091
```

Watch the Jobs while you screen: `kubectl -n hr get jobs,pods -w`.

## What we saw

Measured on 2026-10-23 in kind (v0.33.0, Kubernetes v1.37.0, Podman, Gemma 4 E4B).
The **k3d** row is from 2026-10-24, in the cluster of
[`0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/) (k3d v5.9.0, K3s v1.36.4):

| Test | Result |
|---|---|
| terminal: OPN-101 (6 CVs, 4 at once) | the right shortlist (CV-101-01, -02, -05) in 6 of 6 runs, 26–32 s |
| terminal: OPN-102 (4 CVs) | the right shortlist (CV-102-01, -03), 16–17 s |
| terminal: OPN-101 with `MAX_CONCURRENCY=1` | 46.0 s |
| laptop web: both openings at once | both shortlists right, 28 s and 40 s |
| cluster: both openings at once, 3 runs | 3 of 3 right · 51–71 s for both |
| **k3d**: both openings at once | both shortlists right (CV-101-05, -01, -02 · CV-102-01, -03) · Jobs 49 s and 41 s |
| a request for the CVs with a wrong token | `403 Wrong token` |
| images | screener 368 MB · backend 518 MB · frontend 55.7 MB |

- **The model quoted the candidate's own SUMMARY as proof.** Self-praise is
  not evidence: the code now ignores quotes from the SUMMARY.
- **The model invented a quote** ("2021 - now", which is not in the CV). The
  code checks every quote against the CV text and ignores the ones it cannot
  find. The UI marks them with ⚑.
- **Years were wrong when the model counted them.** Now the code numbers the
  jobs, the model only picks the jobs that count, and the code adds the years.
- **One reply without the `jobs` list failed the whole Job** in the cluster
  (a pydantic `Field required` error). Kubernetes ran the Job again, and the
  second pod was fine: 71 s instead of about 50 s. The fix: a default
  (`default_factory=list`) for every list field, and `RetryPolicy` on
  `screen_cv` — a bad reply now retries one CV, not 6.

## Clean up

```bash
kubectl delete namespace hr
```
