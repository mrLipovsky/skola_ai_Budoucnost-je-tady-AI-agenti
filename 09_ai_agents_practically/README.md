# AI agents, practically

Five complete solutions to real business problems, built with LangChain 1.3 and
LangGraph 1.2. Each one is something you could actually put in front of a
colleague, and each one solves **one new problem** the previous ones don't.

Everything runs locally and free by default, on `google/gemma-4-26b-a4b` in LM
Studio, through one gateway (`0_infra`).

## The five examples in one sentence each

| # | Name | What it does | The one new problem it solves |
|---|---|---|---|
| **[1](1_customer_support_agent/)** | Support desk | Talks to a customer, looks things up, **issues refunds** | The agent can **act** — so big actions must wait for a human |
| **[2](2_data_analyst_agent/)** | Data analyst | You ask a question, the model **writes SQL**, runs it, charts it | The model **writes its own queries** — so it might write a dangerous or wrong one |
| **[3](3_document_intake_agent/)** | Invoice intake | Reads 8 invoices **at once**, checks them with plain code, pays or rejects | Many documents in **parallel**; the model reads, **code decides** |
| **[4](4_research_team_agent/)** | Research team | Splits a topic into 3 questions, 3 **agents research in parallel**, a critic checks, a writer writes | **Several agents**, each with its own memory, so nothing overflows |
| **[5](5_production_service/)** | Production service | Example 1 **behind an HTTP API** | Streaming, saving conversations to disk, approving **hours later**, evals |

Memorise this line:

> **1** build one that acts → **2** let it write queries → **3** run it on a batch → **4** run several together → **5** put it behind an API.

```mermaid
flowchart LR
    GW["<b>0 · gateway</b><br/><i>one alias, any model</i>"]

    GW -.-> L1
    GW -.-> L2
    GW -.-> L3
    GW -.-> L4
    GW -.-> L5

    L1["<b>1 · support desk</b><br/>build one that acts"] --> L2["<b>2 · analyst</b><br/>let it write queries"]
    L2 --> L3["<b>3 · intake</b><br/>run it on a batch"]
    L3 --> L4["<b>4 · research team</b><br/>run several together"]
    L4 --> L5["<b>5 · service</b><br/>put it behind an API"]

    L1 -.->|"same agent"| L5
```

## Start here

```bash
cd 0_infra
cp .env.example .env        # add your OpenRouter key
docker compose up -d

lms unload --all
lms load google/gemma-4-26b-a4b --gpu max
```

Then any lesson:

```bash
cd 1_customer_support_agent
uv sync
uv run seed.py
uv run main.py
```

## The pattern that changes each time

- **1** → one agent + tools + a human approval gate
- **2** → no agent loop; a hand-drawn **retry loop** (write SQL → run → error → try again, max 3)
- **3** → **fan-out / fan-in**: split the batch, process each invoice in parallel, collect, then check the whole set (duplicates)
- **4** → **fan-out of agents** + a critic that can send them back (max 2 rounds)
- **5** → nothing new in the agent; everything new is **around** it (API, storage, evals)

## Where the human is

- **1**: approves refunds over $500 — only those, not every refund
- **2**: nobody — safety is in code (read-only database)
- **3**: gets **one** review queue for the 3 invoices the rules couldn't settle
- **4**: nobody — a model plays "critic"
- **5**: same as 1, but over HTTP, maybe hours later, maybe a different person

## What could go wrong (the reason each example exists)

- **1**: refunding $18,400 by mistake
- **2**: deleting data — or *saying* you deleted data when you didn't
- **3**: paying an invoice whose numbers don't add up
- **4**: a confident brief with a section missing, or a run that never ends
- **5**: losing the conversation on restart; a prompt tweak silently breaking the approval gate

## The one rule shared by all five

**The model proposes; code decides.** The model reads, writes SQL, extracts
fields, plans research. Plain code checks the amount, refuses writes, does the
arithmetic, picks the next step, and puts a limit on every loop.

Each lesson's own README explains its details and the bugs found by running it.

## What you need

| | |
|---|---|
| Docker | for the gateway (and lesson 5's container) |
| LM Studio | `google/gemma-4-26b-a4b` + `text-embedding-nomic-embed-text-v1.5` |
| uv | each lesson is its own project |
| OpenRouter key | free tier; only lesson 5's judge strictly needs it |

Without LM Studio, lessons 2–5 fall through to the same model on OpenRouter.
Without an OpenRouter key, lessons 1–4 run fine on LM Studio alone. **Lesson 1
requires LM Studio** — its committed vector index is in nomic-embed's 768-dim
space, and there is no substitute for that, only a wrong answer.
