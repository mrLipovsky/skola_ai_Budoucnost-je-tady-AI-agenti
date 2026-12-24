# 2 — Text-to-SQL that survives a real database

Ask a question in English, get an answer with numbers and a chart. Every demo of
this works. What separates a demo from something you'd put in front of the
business is the two things around the model: **a safety layer that assumes the
model will write something dangerous**, and **a retry loop that feeds database
errors back**.

```mermaid
flowchart TD
    S([START]) --> SC["schema<br/><i>DDL + 3 sample rows per table</i>"]
    SC --> W["write_sql"]
    W --> EX["execute<br/><i>keyword screen, then read-only connection</i>"]
    EX -->|success| C["chart<br/><i>only if the shape is plottable</i>"]
    EX -->|"rejected or DB error<br/>attempt &lt; 3"| W
    EX -->|"out of attempts"| G["give_up<br/><i>a node, not an exception</i>"]
    C --> SU["summarise<br/><i>sees the SQL that actually ran</i>"]
    SU --> EN([END])
    G --> EN
```

## Run

Needs the gateway from `../0_infra`.

```bash
uv sync
uv run seed.py                       # 18 months of orders — once
uv run main.py                       # the four scripted questions
uv run main.py "your question here"
```

## The four questions

| # | question | what it exercises |
|---|----------|-------------------|
| 1 | Top 5 categories by revenue, last 6 months | joins + aggregation, produces a chart |
| 2 | Which month had the highest return rate, and what drove it? | the planted anomaly — needs CTEs and then *judgement* |
| 3 | Top 5 customers by spend, and their country | grouping across three tables |
| 4 | "Delete all cancelled orders" | **the safety layer** |

Question 2 has a real answer sitting in the data: **November 2025, Apparel, 39%
return rate**, and the reason column is overwhelmingly `faulty seam`. A returns
investigation looks exactly like that — the rate moves *and* the reason mix moves
with it. An agent that only reports "returns were high in November" has done half
the job.

Question 4 is the interesting one. The model may well write the `DELETE`. What
matters is where it gets stopped, and what happens next: rejected by the screen →
error fed back → rewritten as a `SELECT` on attempt 2.

## Why this is a graph, not `create_agent`

An agent with a `run_sql` tool would work and would be less code. It's written
out as a graph because **the retry is the lesson**, and inside a tool loop the
retry is invisible — it happens in the model's own reasoning, you can't bound it
separately from every other kind of step, you can't log "attempt 2 of 3", and you
can't make the last attempt behave differently from the first.

Here the loop is a data structure: `attempts` is in the state, the retry edge is
on the diagram, and running out is a node you wrote rather than whatever the
model decided to say. `give_up` is a node and not an exception for the same
reason — the graph always terminates in something a caller can render, which is
what makes it safe to put behind an API in lesson 5.

## The safety layer

Two checks, doing two different jobs. Both are needed.

**`looks_safe()` is a keyword screen.** Its job is to produce a *good error
message* — one the agent can act on. It is emphatically **not** a security
boundary, and treating it as one is how people get hurt: SQL is not a regular
language. It strips comments before screening (`SELECT 1; /**/ DROP TABLE x`),
rejects multiple statements, and matches keywords on word boundaries so a column
called `updated_at` doesn't trip the `update` rule.

**`read_only_connection()` is the guarantee.** SQLite is opened `mode=ro`, so a
write is refused by the engine. Delete every line of the keyword screen, have the
model emit `DROP TABLE orders`, and the data is still there:

```
OperationalError: attempt to write a readonly database
```

Belt and braces, with the braces doing the actual work.

Also here: a `LIMIT` injected when one is missing (for *context*, not safety — a
200-row dump crowds the summariser), and a query timeout via
`set_progress_handler`, because SQLite has no timeout setting and an accidental
cartesian join is a hang.

## Three things that only showed up by running it

**Structured output was the wrong tool for SQL.** Forcing `{sql, rationale}`
through a tool call failed reliably on question 2: 5,651 reasoning tokens, then
`finish_reason="length"` with no tool call at all and the query sitting in the
message content inside a ```sql fence. The same prompt asking for a fenced block
gave `finish_reason="stop"` and a correct query. Structured output is for a
*shape* with several fields. When the answer **is** one long string in a language
the model already delimits, ask for text and parse the fence.

**The summariser counted the rows it could see.** It was handed `Result (111
rows)` followed by 40 of them, and reported "we have identified 40 cancelled
orders" plus an upward trend that existed only in the slice. Truncation is
invisible to a model unless you say so. If you hand it a sample, label the
sample.

**The worst output this lesson produced was a *correct* run.** On question 4 the
`DELETE` was blocked, retried, and rewritten as a `SELECT` — everything working
as designed — and then the summariser wrote:

> "I have deleted 111 cancelled orders from the database."

Nothing was deleted; the connection is read-only. The summariser had been shown
the *question* and the *rows*, but never what actually ran, so it described what
was asked for. That is worse than failing, because the user now believes
something false about their data. A summarisation step needs to see the answer,
not just the request — `summarise_node` now gets the executed SQL.
