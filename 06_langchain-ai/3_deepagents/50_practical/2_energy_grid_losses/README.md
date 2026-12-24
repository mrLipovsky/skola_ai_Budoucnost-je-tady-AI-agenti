# 2 · Energy — a grid data analyst with a sandbox

The head of grid operations at **Beskydy Grid** (a fictional distribution
system operator) asks:

> Why were the losses in district D4 higher in October 2026 than in the
> months before?

The agent writes Python, runs it on 10 months of smart meter data, follows
what it finds (district → transformers → single meters), draws a chart and
answers. **The model's code never runs in the agent's process.** It runs in a
sandbox: a container with no network, no key and no agent inside.

| What is in the data (`backend/data/generate.py`) | What the analyst must find |
|---|---|
| 6 districts, 180 smart meters, 3 transformers per district, one row per day, Jan–Oct 2026 | — |
| Loss = energy into the district − energy its meters reported. Normal: 4–6 %, more in winter | D4 in October: **18.95 %**, the Jan–Sep average **5.09 %** |
| The data concentrator of transformer **T4-2** fails on 24 October: its 10 meters send nothing | missing readings, about 1,030 kWh |
| The bakery meter **M4-27** reports only 15 % of its use from 14 October | a suspect meter, about 925 kWh |
| A cold week, 20–27 October, in every district | a little more technical loss everywhere — a red herring for D4 |

Real world: energy that goes into a district and is never billed is
"non-technical loss" — theft, fraud and meter faults. EY puts it at
US$96 billion a year worldwide
([EY, a services brochure](https://www.ey.com/content/dam/ey-unified-site/ey-com/en-gl/services/assurance/documents/ey-loss-prevention-services-for-utilities.pdf);
other papers say over US$25 billion, so the size is not certain). Research
on smart meter data looks for exactly the two planted causes:
"detection of energy theft and metering defects"
([Yip et al., 2018](https://research.monash.edu/en/publications/detection-of-energy-theft-and-metering-defects-in-advanced-meteri/)).

## The agent — a deep agent whose hands are in a box

```text
 the Job's pod                                   the sandbox Pod
 ┌──────────────────────────────┐   exec        ┌──────────────────────────────┐
 │ create_deep_agent            │ ────────────► │ python /workspace/step3.py   │
 │   write_todos   (the plan)   │ ◄──────────── │ pandas, matplotlib           │
 │   write_file, read_file, ... │  stdout,      │ /workspace/data/*.csv        │
 │   execute                    │  files        │ /workspace/charts/*.png      │
 │ the model: on the gateway    │               │ no network · no token · 1 CPU│
 └──────────────────────────────┘               └──────────────────────────────┘
          │  Analysis (JSON)
          ▼
 code (checks.py): every number again, from the same CSV files
```

| Who | Does |
|---|---|
| the agent (`analyst.py`) | plans with `write_todos`, writes scripts with `write_file`, runs them with `execute`, returns an `Analysis`: the loss, the baseline, each cause with its meters and its kWh |
| the sandbox (`sandbox.py`) | a `BaseSandbox`: deepagents builds `ls`, `read_file`, `write_file`, `edit_file`, `glob` and `grep` from its `execute`, so every file the model touches is in the box too |
| `gridlib` (`sandbox/gridlib.py`) | tested building blocks in the box: loss per month, the baseline, missing readings and the change in use per meter, with kWh. The model's scripts import it. It finds nothing by itself |
| code (`checks.py`) | computes the loss and the baseline again, checks each meter (no readings? really less than before?), computes each cause's kWh from the data, and checks that the causes add up to the extra loss |
| code (`main.py`) | sends every problem back to the agent once, as a list. A turn that ends with no `Analysis` gets one short turn more: answer now |

**Why a sandbox.** The model writes code that nobody has read, and the
agent runs it. In the agent's own process, that code could read the
gateway key, call any server, or delete files. In the box it can do none of
that. It can only waste its own CPU for 2 minutes per command.

## Building blocks

- `execute` and a **custom sandbox backend**: a `BaseSandbox` with 4 methods — `execute`, `upload_files`, `download_files`, `id`
- `CompositeBackend(default=sandbox)`: `execute` always goes to the **default** backend. `/large_tool_results/` goes to the run's state, because the sandbox user may not write to `/`
- `TodoListMiddleware`: deepagents 0.7 no longer adds `write_todos` by itself
- `ToolCallLimitMiddleware(run_limit=30, exit_behavior="end")`: a budget that code sets
- `response_format=ToolStrategy(Analysis)`, and a checkpointer for the second turn
- `retry_runaway` (`model.py`): a `wrap_model_call` middleware
- `run_what_you_wrote` (`analyst.py`): a `wrap_tool_call` middleware. After `write_file` of a `.py` file, the tool result says: now run it
- `stream(..., stream_mode=["updates", "values"], version="v2")`

## How it runs: a Job per question, and a sandbox Pod per Job

The work ends: one question in, one answer out — a **Job**, as in example 1.
New here: the Job's pod creates a **second pod**, the sandbox, and talks to
it through the Kubernetes API.

```text
 browser ──► frontend ──► backend ×2 ── creates ──► Job grid-analyst-xxxxx
                            ▲  ▲  ▲                   │  ServiceAccount "analyst"
                            │  │  └── GET the data ───┤
                            │  └───── POST progress ──┤   creates, exec, deletes
                            └──────── POST answer ────┘ ─────────────► Pod grid-sandbox-xxxxx
                                                                        NetworkPolicy: nothing in, nothing out
```

| The sandbox Pod (`k8s/sandbox-pod.yaml`) | Why |
|---|---|
| `sandbox-policy.yaml`: a NetworkPolicy with no rules for `app: grid-sandbox` | no internet, no gateway, no Postgres. k3s enforces NetworkPolicy. `exec` still works: it goes from the API server through the kubelet |
| `automountServiceAccountToken: false` | the code in the box cannot talk to Kubernetes |
| non-root, read-only root, `drop: ["ALL"]`, `emptyDir` for `/workspace` and `/tmp` | it can write only its own scratch space |
| `limits: {cpu: "1", memory: 1Gi}`, a 120 s timeout per command | an endless loop costs one CPU for 2 minutes |
| `activeDeadlineSeconds: 1800` and an `ownerReference` to the Job's pod | a sandbox never outlives its analysis: delete the Job, and Kubernetes deletes the box |

The `analyst` ServiceAccount (`k8s/rbac.yaml`) may create, read and delete
Pods and `exec` into them, in its own namespace. The backend's `grid-ops`
account may only create Jobs.

On the laptop the box is a Podman (or Docker) container:
`--network none --read-only --memory 1g --cpus 1 --pids-limit 256`.

## Folders

| Folder | What | Image |
|---|---|---|
| `agent/` | `analyst.py` (the agent, its schema, its middleware), `sandbox.py` (the two boxes), `checks.py` (what code checks), `main.py` (the run, the second turn, the result), `model.py`, `expected.json` | `grid-analyst` (the Job) |
| `sandbox/` | `Dockerfile`: Python 3.12, pandas, matplotlib, a non-root user. `gridlib.py`: the building blocks, read-only in `/opt/grid` | `grid-sandbox` |
| `backend/` | FastAPI, **no model and no sandbox inside**: `server.py`, `jobs.py`, `store.py`, `data/` (4 CSV files and `generate.py`) | `grid-backend` |
| `frontend/` | React + TypeScript: ask, watch the plan and the commands, read the answer, the checks, the chart and the scripts | `grid-frontend` (nginx) |
| `k8s/` | namespace `energy`, `secrets.yaml` (local default keys), Postgres, RBAC, the NetworkPolicy, backend, frontend, `agent-job.yaml` and `sandbox-pod.yaml` (both templates, in ConfigMaps) | |

## Run it

The AI gateway with `unsloth-gemma4-26b`, as in example 1. Build the
sandbox image first — the agent starts it on the laptop too.

**1 · The agent alone (the terminal)**

```bash
podman build -t localhost/grid-sandbox:1.0 sandbox     # once
cd agent && uv sync
uv run main.py                                          # the D4 question, 2-5 minutes
uv run main.py "Did the cold week at the end of October raise the losses in every district?"
```

On Docker, set `SANDBOX_CLI=docker`. At the end it prints how many of the
planted causes it found.

**2 · The web app on the laptop** — two terminals. A "Job" is a local process, the sandbox a local container.

```bash
cd backend && uv sync && uv run server.py          # http://localhost:8112
cd frontend && npm install && npm run dev          # http://localhost:5192
```

**3 · In Kubernetes** — the k3d cluster from
[`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/).
On Podman, write `podman` for `docker`.

One script does all of it: `./k8s/deploy.sh`. It builds the images, imports them,
applies `k8s/`, restarts the pods that run them and keeps the port-forward
open, also when a pod is replaced. Run it again after every change.
`--no-forward` skips the port-forward. The same steps by hand:

```bash
docker build --load -t localhost/grid-sandbox:1.0 sandbox
docker build --load -t localhost/grid-analyst:1.0 agent
docker build --load -t localhost/grid-backend:1.0 backend
docker build --load -t localhost/grid-frontend:1.0 frontend
k3d image import localhost/grid-sandbox:1.0 localhost/grid-analyst:1.0 \
  localhost/grid-backend:1.0 localhost/grid-frontend:1.0 -c langchain-agents

kubectl apply -k k8s/
kubectl -n energy port-forward svc/frontend 8095:80                   # http://localhost:8095
```

Watch both pods of an analysis: `kubectl -n energy get jobs,pods -w`.

## What we saw

All runs on 2026-10-25, Gemma 4 26B-A4B through the gateway, the D4 question.
"Found" = both planted causes, with the right meters (`expected.json`).

| Where | Found | Loss and baseline | Explained | Problems at the end | Time |
|---|---|---|---|---|---|
| laptop, run 1 | 2 of 2 | right | 98 % | 0 | 289 s |
| laptop, run 2 | 2 of 2 | right | 108 % | 0 | 844 s |
| k3d, run 1 | 2 of 2 | right | 98 % | 0 | 463 s |
| k3d, run 2 | 2 of 2 | right | 98 % | 3 | 353 s |

- **The kill test.** In each k3d run the test deletes the agent's pod after
  about 20 s. Its sandbox Pod was gone in the same second (the
  `ownerReference`), and the Job's second pod did the analysis again.
- **The 3 problems of k3d run 2** are real, and small: the agent added 3
  meters with one missing day each to the T4-2 cause. Code says so in the UI.
  Its second turn had 19 problems, so code kept the first.
- **Every run needed the safety nets.** In each one, a reply ran away
  (`retry_runaway`), or a turn ended with no `Analysis` (the "answer now"
  turn), or both. Without them, half of the runs end with no answer.

Before `gridlib`, the same agent with pandas alone found both causes in 2 of
the last 5 laptop runs, and no answer of 8 k3d runs passed the code checks. It forgot to join the meters to their district (a loss of -411 %),
took one month as the baseline, and named the 10 silent T4-2 meters as
"tampering". The sandbox is the same either way. What changed is what is in
it.

## Clean up

```bash
kubectl delete namespace energy
```
