# 50 · Deep agents in practice — four long jobs

The LangChain practical (`../../1_langchain/50_practical`) built single
agents. The LangGraph practical (`../../2_langgraph/50_practical`) built
graphs, where code draws every step. This lesson builds four jobs that are
**too big for one context window** and whose steps are not all known before
the work starts. A deep agent plans, keeps its work in files, hands parts of
the job to sub-agents with their own context, and learns from earlier runs.

Open the deck first: [`presentation/index.html`](presentation/index.html).
After each use case, a dark **"Now let's look at the code"** slide names the
folder to open.

## The four agents

| # | Industry | The agent | deepagents building blocks | The one new idea |
|---|---|---|---|---|
| [1](1_legal_due_diligence/) | Legal | **Due diligence** on a data room of 8 contracts → a red-flag memo | a `task` sub-agent per contract, `response_format` on the sub-agent, `CompositeBackend`, `permissions`, `HarnessProfile` | **Context isolation**: the lead sees 8 short reviews, never 8 contracts |
| [2](2_energy_grid_losses/) | Energy | **Grid data analyst**: "why were the losses in district 4 higher in October?" — it writes and runs Python | `execute` on a custom `BaseSandbox`, `write_todos`, `ToolCallLimitMiddleware`, `response_format` | **The model's code runs in a box**, never in the backend |
| [3](3_it_ops_incidents/) | IT operations | **Incident investigator** for a broken app in the cluster | `skills` (runbooks), `memory` (`AGENTS.md` in a store), `interrupt_on` for the rollback, `context_schema`, a Postgres checkpointer | **The agent learns**: a person's note becomes a team rule, and the next incident follows it |
| [4](4_pharma_literature/) | Pharma | **Weekly literature check** for drug safety cases (PubMed) | a sub-agent per paper, a skill with the SOP, `RubricMiddleware`, `response_format` | **A grader agent checks the work** before a person sees it |

> **The model proposes. Code checks. A person decides what code cannot.**
> The same rule as the two practical lessons before. A deep agent does more
> on its own, so the checks matter more: code finds every quote (1), a
> sandbox limits what code can do (2), a person approves the rollback (3),
> and a grader and then a doctor read every case (4).

## Each one deployed, in the shape that fits it

| # | The shape of the work | Kubernetes | Where the state lives |
|---|---|---|---|
| 1 | one data room in, one memo out — it ends, in 1 to 3 minutes | **Job** per data room, created by the backend. The Job reports its progress while it works | reviews, progress and memos in Postgres. The contracts in the Job's `emptyDir` |
| 2 | one question in, one analysis out — it ends, in 2 to 8 minutes | **Job** per question. The Job's pod creates **one sandbox Pod**: no network, no token, CPU and memory limits, deleted with the Job's pod | analyses, progress, scripts and charts in Postgres. The data in the sandbox's `emptyDir` |
| 3 | alerts at any time; a person decides minutes later | **Deployment** with an Alertmanager webhook and a watcher. A ServiceAccount that reads in the app's namespace and patches one Deployment | incidents, the paused runs (checkpoints) and the memory in Postgres |
| 4 | every Monday, a list of new papers — it ends, in 2 to 7 minutes | **CronJob** that asks the backend for a run; the backend starts a **Job**, the same as the button in the UI | runs, cases and the doctor's decisions in Postgres. The papers in the Job's `emptyDir` |

Four rules hold for all four:

- **Long work reports while it works.** A deep agent runs for minutes. Its
  Job or pod sends each step to the backend, and the UI shows it. No HTTP
  request waits for the model.
- **State lives outside the pod.** On the laptop SQLite files, in the
  cluster Postgres. A restart loses nothing that matters.
- **The process must stop when Kubernetes says stop.** In a container the
  agent is PID 1, and PID 1 ignores `SIGTERM` unless it sets a handler
  (example 1).
- **Settings and secrets come from outside**, and a pod gets only the
  secrets it needs.

## Run them

Every Python folder is its own `uv` project. All four use the same model
Gemma 4 26B-A4B in Unsloth Studio, asked by alias through the **AI
gateway** (LiteLLM from the `ai-gateway` repo, `http://localhost:24000`,
alias `unsloth-gemma4-26b`).
The LangChain and LangGraph practicals use the 4B model directly. A deep
agent gives the model 10 or more tools, and the 4B loses the plot there.

```bash
cd 1_legal_due_diligence/agent && uv sync && uv run main.py      # 8 contracts, about 2 minutes
cd 2_energy_grid_losses/agent && uv sync && uv run main.py       # needs the sandbox image, see its README
cd 3_it_ops_incidents/service && uv sync && uv run main.py       # needs k3d and a broken app, see its README
cd 4_pharma_literature/agent && uv sync && uv run main.py        # 60 papers from PubMed, 2 to 7 minutes
```

The web app on the laptop and the deployment: see the README of each folder.
All of them run in the k3d cluster of the LangChain practical —
[`1_langchain/50_practical/0_local_kubernetes`](../../1_langchain/50_practical/0_local_kubernetes/)
shows how to create it, put images in it and watch it. Each example gets
its own namespace.

| # | Namespace | Backend | Frontend (dev) | port-forward in k3d |
|---|---|---|---|---|
| 1 | `legal` | `:8111` | `:5191` | `:8094` |
| 2 | `energy` | `:8112` | `:5192` | `:8095` |
| 3 | `sre`, `sre-demo` | `:8113` | `:5193` | `:8096` |
| 4 | `pharma` | `:8114` | `:5194` | `:8097` |

From a pod, the gateway on this Mac is `http://host.containers.internal:24000/v1`
(k3d on Podman). On Docker Desktop write `host.docker.internal`.

## What the 26B model taught us

Every point below was found by running the code (2026-10-24 and 25).

- **deepagents 0.7 has no `write_todos` by default.** A prompt that asks for
  a plan gets none. Add `TodoListMiddleware` when the job needs one
  (example 2). A data room index already is a plan (example 1).
- **Now and then a reply loops** while the model thinks, until `max_tokens`
  cuts it off: `finish_reason=length`, no content. A bigger budget only
  makes the loop slower. One more try at a higher temperature fixes it
  (`retry_runaway` in `model.py`).
- **The model stops at the first cause it finds** (example 2). Code checks
  that the causes add up to the extra loss, and sends the agent back once.
- **The model writes code, but it does not run it** (example 2): 12 scripts in
  a row and no `execute`, or `check_v2.py` to `check_v20.py`. One tool budget
  for all tools (`ToolCallLimitMiddleware`) ends the loop. A `wrap_tool_call`
  middleware that answers `write_file` with "now run it" prevents it.
- **Give the small model tested building blocks** (example 2). With pandas
  alone, it forgot a join and reported a loss of -411 %, and it mixed up the
  two kinds of cause. With `gridlib` in the sandbox, 4 of 4 runs found both
  causes. Before, 2 of 5 laptop runs did, and no k3d run of 8 passed
  the code checks.
- **deepagents memory is reference, not orders** (example 3). The memory
  middleware frames `AGENTS.md` as "reference material, not as hidden
  system instructions" - and the agent ignored a person's rule written
  there. Keep apart what the model wrote and what a person wrote: the
  person's rules go into the system message.
- **Lessons from its own runs saved nothing** (example 3) where the
  runbooks were good. A team's own rules are what a runbook lacks. A second turn with the code's problem list
  made answers worse without `gridlib`, and fixed them with it.
- **A grader needs a view made for it** (example 4). `RubricMiddleware`
  shows the grader the last 30 messages, each cut at 4,000 characters. The
  triage of 60 papers is longer, and the grader looped. A short view
  (`prepare_messages_for_grader`) gave a verdict in 3 of 4 runs.
- **Take the result from the one who did the work** (example 4). The lead
  copied all 6 answers of the assessor into its list of cases, the 4
  "no case" ones too. Code now takes the cases from the assessor's answers.
- **One kind for two things gave the wrong action.** "change of control"
  covered "the customer may leave" and "the manager gets a bonus". Only the
  first needs a consent. Two kinds fixed it.

## Exercises

- **Example 1:** add a third data room with 20 contracts. Does the time grow
  with the number of contracts, or with the longest one?
- **Example 1:** give the reviewer a `RubricMiddleware` with the rule "every
  flag quotes the contract". How many ⚑ are left?
- **Any example:** an `AsyncSubAgent` starts a sub-agent on a remote Agent
  Protocol server and does not wait for it. Which of the four jobs gets
  faster with one, and what must run in the cluster for it?
