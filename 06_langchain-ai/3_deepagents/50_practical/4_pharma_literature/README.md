# 4 · Pharma — a weekly literature check with a grader

**Sněžka Pharma** (a fictional drug maker) holds the marketing authorisation
for a semaglutide product. The law makes it read the medical literature for
side effects of its product: EMA's GVP Module VI says "no less frequently
than once a week". A paper that describes one patient with a side effect is
a case, and the case goes to the authority.

So every Monday at 06:00 a CronJob checks the papers that PubMed added last
week. For the test week (2026-10-12 to 18) that is **60 papers**, and a
person found **2 cases** in them:

| PMID | Why it is a case | Why it is easy to miss |
|---|---|---|
| 42871539 | a case report: a 52-year-old patient with severe iron deficiency anemia on semaglutide | - |
| 42872071 | a case series: **case 4** of 5 had pancreatitis on semaglutide | the other cases are about tirzepatide - a paper "about another drug" |

And papers that look like a case, but are not (`expected.json`):

| PMID | Why not |
|---|---|
| 42877389, 42862792, 42862815 | the effect is a **wanted** one: atrial fibrillation stopped, weight went down |
| 42865987 | a case series of **tirzepatide**, not our product |
| 42892915 | a cohort of 462 patients: a study, not one identifiable patient |

A case is valid only with all 4 elements of GVP VI: an identifiable
reporter, an identifiable patient, the suspect product, and an adverse
reaction. "The lack of any of these four elements means that the case is
considered incomplete". The SOP in `agent/skills/case-validity-sop/` spells
them out for the agents.

The new idea: **a grader agent checks the work before a person sees it.**
`RubricMiddleware` stops the lead agent from finishing. A second agent reads
the work against a rubric, and sends it back with what is missing.

## The agents — a lead, an assessor per paper, and a grader

```text
 PubMed (E-utilities) ──► 60 papers as files: /papers/INDEX.md, /papers/<pmid>.md
                                    │
                    ┌───────────────▼──────────────────────────────────────┐
                    │ the lead (create_deep_agent)                         │
                    │   triages EVERY paper: assessed / safety_relevant /  │
                    │   not_relevant                                       │
                    │   task ──► case-assessor  (one paper per call)       │
                    │            skill: case-validity-sop                  │
                    │            → CaseAssessment: verdict + 4 quotes      │
                    │   before it may end: RubricMiddleware ──► the grader │
                    │            satisfied / needs_revision (with the gap) │
                    └───────────────┬──────────────────────────────────────┘
                                    ▼
                    code (checks.py): every quote in the abstract? every paper triaged?
                                    ▼
                    the doctor's queue: confirm or reject, with a name and a note
```

| Who | Does |
|---|---|
| the lead (`screening.py`) | reads `INDEX.md`, triages all 60 papers, sends each paper with a patient on semaglutide to the case-assessor, returns a `WeeklyReport` |
| the case-assessor (a sub-agent) | reads the SOP (a skill) and ONE paper. Returns a `CaseAssessment`: `valid_case` or `no_case`, why, and a quote for each element |
| the grader (`RubricMiddleware`) | a second agent with `read_paper`. Grades the triage and the answers against `RUBRIC`: did every patient case reach the assessor? is each case an unwanted effect? |
| code (`checks.py`, `main.py`) | takes the cases from the assessor's answers - not from the lead. Checks every quote word for word in the abstract. Sends the lead back once for a paper it triaged `assessed` but never sent |
| the doctor | confirms or rejects each case in the UI. The decision is final, with a name, a time and a note |

Who checks what - each one checks what the one before cannot:

| Question | Who answers it | Why not the one before |
|---|---|---|
| Is the effect unwanted? One patient? Our drug? | the assessor, then the grader | judgment - code cannot read medicine |
| Is the quote really in the abstract? Is every paper triaged? | code | the grader can only believe the transcript |
| Is it a case we send to the authority? | the doctor | a regulator asks who decided, and a model is not a who |

## Building blocks

- `subagents=[{"name": "case-assessor", "skills": [...], "response_format": ToolStrategy(CaseAssessment), "permissions": [...]}]`
- `skills=["/skills/"]` on the sub-agent: the SOP is read only when an assessor needs it
- `RubricMiddleware(model, system_prompt, tools, prepare_messages_for_grader, max_iterations=3, on_evaluation)`, and the rubric in the input state: `{"messages": [...], "rubric": RUBRIC}`
- `CompositeBackend` with `/papers/` and `/skills/` as read-only `FilesystemBackend` routes (`permissions`)
- `HarnessProfile`: no general-purpose sub-agent - the lead has one helper
- `response_format=ToolStrategy(WeeklyReport)` on the lead

## How it runs: a CronJob that asks the backend

```text
 namespace pharma
 ┌──────────────────────────────────────────────────────────────────────────┐
 │ CronJob weekly-check ──POST /api/runs/weekly──► backend (2 pods)        │
 │ (Mon 06:00, curl, a token)                        │  ServiceAccount       │
 │ the button in the UI ──POST /api/runs─────────────┤  safety-team: Jobs   │
 │                                                   ▼                      │
 │                              Job pv-check-xxxxx: PubMed → agents → report│
 │                                                   │ /progress, /result   │
 │ frontend ◄── backend ◄────────────────────────────┘                      │
 │                │                                                         │
 │                ▼  Postgres: runs, cases, decisions                       │
 └──────────────────────────────────────────────────────────────────────────┘
```

| Choice | Why |
|---|---|
| the CronJob only calls the backend, it does not run the agent | one way in for both triggers: every run gets a record, a token and the same Job spec (`agent-job.yaml`). The CronJob needs no Kubernetes rights |
| `concurrencyPolicy: Forbid`, `startingDeadlineSeconds: 3600` | never two checks at once. If the cluster was down at 06:00, it starts until 07:00 |
| `timeZone: Europe/Prague` | 06:00 local time, also after the clock change |
| `ttlSecondsAfterFinished: 86400` on the Job | its logs stay for a day: "what ran on Monday?" |
| the agent Job has no ServiceAccount token | it needs PubMed and the gateway, not Kubernetes |
| a case decision is final (409 on a second one) | the audit trail keeps the first decision and who made it |

## Folders

| Folder | What | Image |
|---|---|---|
| `agent/` | `screening.py` (the agents, the rubric), `pubmed.py`, `checks.py`, `main.py` (one week, then exit), `skills/`, `expected.json` | `pv-check` |
| `backend/` | `server.py` (runs, the CronJob endpoint, the queue), `jobs.py`, `store.py` | `pv-backend` |
| `frontend/` | React + TypeScript: the runs with the grader's rounds, the doctor's queue | `pv-frontend` (nginx) |
| `k8s/` | `weekly-check.yaml` (the CronJob), `agent-job.yaml`, the backend, Postgres, RBAC, `deploy.sh` | |

## Run it

The AI gateway with `unsloth-gemma4-26b`. The papers come from PubMed and are
cached in `agent/.cache/`.

**1 · One week in the terminal**

```bash
cd agent && uv sync
uv run main.py                          # the test week: 60 papers, 2 to 7 minutes
uv run main.py 2026-10-19 2026-10-25    # any week
uv run main.py last                     # the last full week, Monday to Sunday
```

**2 · The web app on the laptop** — two terminals. A run is a local process.

```bash
cd backend && uv sync && uv run server.py          # http://localhost:8114
cd frontend && npm install && npm run dev          # http://localhost:5194
```

**3 · In Kubernetes**

```bash
./k8s/deploy.sh                                            # http://localhost:8097
kubectl -n pharma create job --from=cronjob/weekly-check now   # Monday 06:00, now
```

## What we saw

All runs on 2026-10-25, Gemma 4 26B-A4B through the gateway, the test week.

| Run | Cases found | Wrong cases | Grader | Time |
|---|---|---|---|---|
| laptop, terminal | 2 of 2 | 0 | satisfied | 143 s |
| laptop, terminal | 2 of 2 | 0 | **error** (its reply looped) | 252 s |
| laptop, backend + local Job | 2 of 2 | 0 | satisfied, satisfied (after the send-back) | 427 s |
| k3d, from the CronJob | 2 of 2 | 0 | satisfied | 6 min 51 s |

In all 4 runs the lead sent the same 7 papers to the assessor: the 2 cases
and the 5 papers that only look like one. All 32 quotes of the 8 cases were
in their abstracts, word for word. The case 4 of the tirzepatide series was
found in every run.

**What did not work at first, and why:**

- **The lead copied every answer into the cases.** The first `WeeklyReport`
  had a list of cases. The lead put all 6 assessments in it, the 4
  `no_case` ones too. Now the report has no list of cases: code takes them
  from the assessor's answers.
- **The grader looped and gave no verdict.** `RubricMiddleware` gives the
  grader the last 30 messages, each cut at 4,000 characters. The triage of
  60 papers is one tool call and longer than that. With
  `prepare_messages_for_grader`, the grader gets a short view: the triage as
  a table, and each answer on one line. It then said `satisfied` in its
  first round - in 3 of 4 runs.
- **A grader error ends the grading.** `RubricMiddleware` then lets the
  lead finish without a verdict (`grader_error`). `main.py` now gives the
  grader one more round. No run since has needed it, so this retry is not
  yet tested on a live run.
- **The lead triaged a paper `assessed` and never sent it.** Code found it
  (PMID 42866353), sent the lead back once, and the assessor said `no_case`.

## Clean up

```bash
kubectl delete namespace pharma
```
