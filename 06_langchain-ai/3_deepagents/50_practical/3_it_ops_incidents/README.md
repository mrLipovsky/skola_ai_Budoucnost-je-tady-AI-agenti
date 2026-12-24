# 3 · IT operations — an incident agent that learns

**Krkonoše Outdoor** (a fictional web shop) runs its payment step,
`checkout`, in Kubernetes. A release breaks it. An alert comes in. The
agent reads the pods, the logs, the events and the rollout history, finds
the release that brought the fault, and asks a person to roll it back.

The new idea: **the agent learns.** Its memory has two files, and the
difference between them is who wrote them:

| File | Who writes it | In the prompt as |
|---|---|---|
| `RULES.md` | code, from the note of a person who rejects a rollback | **team rules: follow them**, they beat the runbooks |
| `AGENTS.md` | the agent, one lesson at the end of an incident | reference, as deepagents frames memory |

When the on-call engineer rejects a rollback with "ask #payments
instead", the next incident of that kind goes to #payments at once.

| What breaks (`demo-app/break.sh`) | What the cluster shows | The way out |
|---|---|---|
| `bad-config`: a release sets `PAYMENT_TIMEOUT_MS=3s` | the new pod crashes: `invalid literal for int()`, `CrashLoopBackOff` | roll back the release — or what the team's rule says |
| `bad-image`: a release asks for `checkout:1.1`, which does not exist | the new pod never starts: `ErrImagePull`, no logs | roll back the release |

In both, the old pods keep the shop up: a rolling update stops when the
new pods are not ready. That is the moment to find the cause.

Real world: [K8sGPT](https://github.com/k8sgpt-ai/k8sgpt) reads a cluster
and explains what is wrong. The
[Azure SRE Agent](https://learn.microsoft.com/azure/sre-agent/overview)
gathers context when an incident fires, finds the root cause, and suggests
a fix or runs it; PagerDuty
[sends it incidents, runbooks and past patterns](https://www.pagerduty.com/blog/ai/pagerduty-azure-ai-sre-agent).
This example always asks a person before the one change it can make.

## The agent — a deep agent with runbooks, a memory and one write

```text
 Alertmanager ──┐                    ┌───────────────────────────────────────────┐
                ├──► the incident ──►│ create_deep_agent                         │
 the watcher  ──┘    service         │   skills    /skills/*/SKILL.md  (runbooks)│
 (every 10 s)                        │   memory    /memories/AGENTS.md (a store) │
                                     │   tools     9 - read, and ONE write:      │
                                     │             rollback_deployment           │
                                     │   context   IncidentContext (code sets it)│
                                     └──────┬───────────────────────┬────────────┘
                                            │ interrupt_on          │ IncidentReport
                                            ▼                       ▼
                              a person: approve / reject     code checks it
                              (+ a note the agent learns)    against the cluster
```

| Who | Does |
|---|---|
| the agent (`incident.py`) | reads a runbook, finds the cause with the read tools, asks for the rollback, writes one lesson, returns an `IncidentReport` |
| the runbooks (`skills/`) | `pod-crashloop`, `image-pull`, `rollback`. Only their names are in the prompt; the agent reads one when it needs it |
| the memory (`/memories/`) | two files in a LangGraph store (`StoreBackend`), the same for every incident, kept in Postgres. A person can edit both in the UI |
| `team_rules` (`incident.py`) | a `wrap_model_call` middleware: puts `RULES.md` into the system message on every model call |
| the person | approves or rejects the rollback in the UI. Code saves the note of a rejection as a rule |
| code (`checks.py`) | at the alert, BEFORE the agent: which revision fails, which one worked, what changed. After: does the report agree, and is `checkout` healthy? |

What keeps it safe — each one is code, not a sentence in the prompt:

| Guard | Where |
|---|---|
| The model never names a namespace or a Deployment. `context_schema` sets them per run, and the tools read them from `runtime.context` | `incident.py` |
| The ServiceAccount may read in `sre-demo` and patch the one Deployment `checkout` — no Secrets, no exec, no delete | `k8s/rbac.yaml` |
| The rollback waits for a person (`interrupt_on`). The UI shows what it changes, computed by code from the two revisions | `runner.py` |
| The agent may write only `AGENTS.md` - not `RULES.md`, not its runbooks (`permissions`) - and no line may be in that file twice | `incident.py` |
| On the laptop the agent runs as the same ServiceAccount (impersonation), not with your admin rights | `cluster.py` |

## Building blocks

- `skills=["/skills/"]` with a `FilesystemBackend` route: progressive disclosure of 3 runbooks
- `memory=["/memories/AGENTS.md"]` with a `StoreBackend` route: the memory middleware loads the file into every prompt
- a `wrap_model_call` middleware that adds `RULES.md` to `request.system_message`
- `interrupt_on={"rollback_deployment": {"allowed_decisions": ["approve", "reject"]}}`, and `Command(resume={"decisions": [...]})`
- `context_schema=IncidentContext`, and tools with `runtime: ToolRuntime[IncidentContext]`
- `PostgresSaver` / `SqliteSaver`: the run that waits for a person waits in the checkpointer. `agent.stream(None, config)` goes on after a crash
- `PostgresStore` / `SqliteStore`: the memory
- `permissions=[FilesystemPermission(...)]`, `ToolCallLimitMiddleware(thread_limit=3)` for the memory edits, a `wrap_tool_call` that refuses a doubled line
- `response_format=ToolStrategy(IncidentReport)`

## How it runs: a Deployment, and the state in Postgres

Alerts come at any time, and a person decides minutes or hours later. So
this is a **Deployment**, not a Job. The paused run does not wait in the
pod: it waits in Postgres. Replace the pod, and the decision still works.

```text
 namespace sre                                          namespace sre-demo
 ┌───────────────────────────────────────────────┐      ┌────────────────────────────┐
 │ frontend ──► incidents (1 pod)                │ read │ Deployment checkout (2)    │
 │                │  ServiceAccount sre-agent ───┼─────►│   pods, logs, events,      │
 │                │                              │patch │   ReplicaSets = history    │
 │                ▼                              │─────►│ (the one write)            │
 │              Postgres: incidents, checkpoints,│      └────────────────────────────┘
 │                        memory                 │            ▲  break.sh: YOUR kubectl
 └───────────────────────────────────────────────┘            │  (the agent cannot break it)
```

| Choice | Why |
|---|---|
| a Deployment, 1 replica, `strategy: Recreate` | the watcher lives in the process. Two watchers would race. The `UNIQUE` `open_key` in `store.py` still allows only one incident per alert |
| checkpoints in Postgres | the approval works after a pod restart. At start, the service goes on with every run that was busy |
| a cooldown of 3 minutes per alert | after an incident closes, the same alert does not open a new one at once |
| `POST /api/alerts` in the Alertmanager format | a real Alertmanager can call it. The watcher is there because k3d has no Prometheus |

## Folders

| Folder | What | Image |
|---|---|---|
| `service/` | `incident.py` (the agent), `cluster.py` (the 9 tools as plain functions), `runner.py` (start, decide, go on), `checks.py`, `server.py` (the API, the webhook, the watcher), `store.py`, `persistence.py`, `skills/`, `main.py` (one incident in the terminal) | `sre-incidents` |
| `demo-app/` | `app.py` (checkout), `break.sh` | `checkout` |
| `frontend/` | React + TypeScript: `checkout` now, the incidents, the approval with the diff, the memory | `sre-frontend` (nginx) |
| `k8s/` | `namespace.yaml`, `rbac.yaml`, `demo-app.yaml`, and `sre/` with Postgres, the service and the UI. `deploy.sh` | |

## Run it

The AI gateway with `unsloth-gemma4-26b`, and the k3d cluster from
[`1_langchain/50_practical/0_local_kubernetes`](../../../1_langchain/50_practical/0_local_kubernetes/)
— the agent needs a cluster to look at, also on the laptop.

```bash
./k8s/deploy.sh --no-forward          # the demo app, the RBAC - and the rest of k8s/
```

**1 · One incident in the terminal**

```bash
./demo-app/break.sh bad-config
cd service && uv sync
uv run main.py                         # you approve or reject in the terminal
uv run main.py --forget                # the same, with an empty memory
```

**2 · The web app on the laptop** — two terminals. The service runs as the agent's ServiceAccount.

```bash
cd service && uv run server.py                     # http://localhost:8113
cd frontend && npm install && npm run dev          # http://localhost:5193
```

**3 · In Kubernetes**

```bash
./k8s/deploy.sh                        # http://localhost:8096
./demo-app/break.sh bad-config         # an incident opens about 20 s later
```

Do not run the laptop service and the cluster service at the same time:
both watch `checkout`, and both would open incidents.

## What we saw

All runs on 2026-10-25, Gemma 4 26B-A4B through the gateway.

**In k3d** — the watcher opens each incident, the person decides through the API of the UI:

| Incident | What happened | Tool calls | Code checks |
|---|---|---|---|
| 1 · bad config | the agent asked to roll back. **The service pod was deleted** while it waited. From the new pod, the person rejected it with a note ("escalate to #payments"). The run went on from Postgres, and code saved the note in `RULES.md` | 9 | cause and both revisions right, not healthy (as the person wanted) |
| 2 · the same bad config, 3 min later | **escalated at once, no rollback asked** | 7 | cause and both revisions right |
| 3 · bad image | asked to roll back, approved, `checkout` healthy again | 12 | all right |

**What did not work at first, and why:**

- **Lessons alone did not help.** With `AGENTS.md` only, the second
  incident of a kind needed as many tool calls as the first (11 and 11).
  The runbooks already lead straight to the cause: there was nothing left
  to learn. What a runbook does not have is the team's own rules.
- **A rule in `AGENTS.md` was ignored.** The memory middleware of
  deepagents puts that file into the prompt as "reference material, not as
  hidden system instructions". Right for what the model wrote, wrong for a
  rule a person gave: the agent asked for the rollback again. With the
  rule in `RULES.md`, in the system message, it escalated.
- **The model copied the prompt into its memory**: a placeholder line, the
  title a second time, the same lesson 4 times in one run (and then the
  recursion limit). A `wrap_tool_call` now refuses any edit after which a
  line is in the file twice.
- **The agent was right where code was wrong.** Once the image
  `checkout:1.0` was gone from one k3d node. The new pod could not start, so
  the planted config fault never showed. The agent reported "other" and
  escalated; code said "bad config", because it looked only at the revision
  diff. Code now also looks at what the pods show.

## Clean up

```bash
kubectl delete namespace sre sre-demo
```
