# 5 — Shipping it

Lesson 1's agent, unchanged, behind an HTTP API.

That's the point worth noticing before anything else: going to production did
not mean rewriting the agent. `agent.py` here is the same tools, the same system
prompt, the same approval gate. Everything that makes it a service is *around*
it.

## Run

```bash
uv sync
uv run seed.py
uv run uvicorn app:app --port 8100
```

```bash
curl -N -X POST localhost:8100/chat -H 'Content-Type: application/json' \
  -d '{"thread_id":"demo","message":"What is the maximum flight range of the K-7?"}'
```

Or open **http://localhost:8100/** — a small two-panel page over the same
endpoints (see *The UI* below).

| endpoint | |
|---|---|
| `POST /chat` | `{thread_id, message}` → SSE stream |
| `POST /approve` | `{thread_id, decisions}` → SSE stream, resumes a parked thread |
| `GET /threads` | every conversation, and which ones are waiting on a human |
| `GET /threads/{id}` | the conversation, and whether it's waiting for approval |
| `GET /usage/{id}` | tokens, model calls and latency for that thread |
| `GET /health` | |
| `GET /` | the UI (`static/index.html`) |

## The UI

`static/index.html`, served at `/`. One file, no framework, no build step —
the API above is the product, this is a window onto it, with **both ends of an
interrupt visible at once**:

- **Customer chat** (left). Tokens stream in, every tool call shows as a chip
  (*"checking your order…"*), and a refund over $500 ends the turn with an
  approval card instead of an answer. The composer locks: the conversation is
  parked.
- **Supervisor queue** (right). Every thread waiting on a human, read from
  `checkpoints.sqlite` — not from memory. Approve, edit the amount, or reject
  with a reason that goes back to the agent. The customer's chat picks up the
  resumed turn.

Three things worth doing in front of a room:

1. Send scenario 1 — the buttons above the chat are the six messages the eval
   suite checks. Watch it stop.
2. **Kill the server.** The header goes red. Start it again, press ↻ — the
   parked refund is still in the queue. Approve it. That is `AsyncSqliteSaver`
   plus a `thread_id`, and nothing else.
3. Open the page in a **second browser window** and approve from there. The
   first window's chat catches up — the approver was never in the original
   HTTP call.

The page polls `/threads` for the queue and `/threads/{id}` while a thread is
parked. A real front-end would hold a websocket; a lesson does not need one.

## The three hard things about putting an agent behind HTTP

**It is slow.** A tool-calling turn takes tens of seconds. A request that
returns nothing until it finishes looks broken and gets retried by every proxy
in the path. So `/chat` streams: `token` events for the typing effect,
`tool_call` events so the UI can say *"checking your order…"*, and a terminal
`done` or `error` — always terminal, because a stream that dies mid-flight
leaves the client hanging forever.

**It is stateful, and the state must outlive the process.** `AsyncSqliteSaver`,
keyed by `thread_id`. This is not theoretical — the flow below was tested by
actually killing the server:

```mermaid
sequenceDiagram
    actor C as Client
    participant S as FastAPI
    participant A as Agent
    participant DB as checkpoints.sqlite

    C->>S: POST /chat
    A-->>C: event: tool_call lookup_order
    A-->>C: event: tool_call issue_refund $15,640
    A->>DB: checkpoint (interrupted)
    A-->>C: event: approval_required
    Note over C,DB: stream ends — nothing held in memory

    Note over S: server killed, then restarted

    C->>S: GET /threads/t2
    S->>DB: aget_state
    DB-->>C: 6 messages, waiting_for_approval: true
    C->>S: POST /approve
    S->>A: Command(resume=decisions)
    A->>DB: refund executes, checkpoint updated
    A-->>C: event: token … event: done
```

**It stops and waits for a human.** An interrupt is not an error and it is not
an answer — it's a request addressed to someone who isn't in the HTTP call.
`/chat` ends the stream with `approval_required`; `/approve` resumes the same
thread, possibly hours later, possibly from a different person on a different
machine. The `thread_id` and the checkpoint are the entire mechanism.

## Evals

```bash
uv run evals/run_evals.py     # → evals/report.md
```

**Check what you can check; judge only what you can't.**

"Did it call `issue_refund`?" and "did the approval gate fire?" are *facts* —
they're in the message list, and `in` answers them faster and more reliably than
any model. "Did it correctly explain why the refund was declined?" has a hundred
acceptable phrasings, and that's the only thing the judge is for.

Most eval harnesses get this backwards and send everything to a judge, which is
how you end up with a suite that's expensive, slow, and still can't tell you
whether the tool was called.

Current state: **6/6 deterministic checks pass.** The judged half needs
`OPENROUTER_API_KEY` in `../0_infra/.env` — the `judge` alias is deliberately not
the local model, because the Q4 build degenerates into a repetition loop while
emitting a verdict. If the key is missing the report says *"not run"* rather
than falling back, because a broken judge that still emits pass/fail is worse
than no judge: the numbers look fine.

## Operational details worth copying

**PII rules must be written against what the system does with the data.**
`PIIMiddleware("credit_card", strategy="block")` is here, first in the middleware
list so a blocked message never reaches the model, the tools, or the checkpoint —
a card number pasted into support chat would otherwise be written to the
checkpoint database and sit there forever.

What's deliberately *not* here is `PIIMiddleware("email", strategy="redact")`.
It's the obvious next line and it would break this agent completely: customers
identify themselves by email, `get_customer_orders` takes an email, and the agent
would be handed `<redacted>` and unable to find anyone. A PII policy copied from
another service is how you ship an agent that cannot work.

**Per-thread usage, not per-request.** The gateway already logs spend per
request — that's the right place for billing. What it can't tell you is which
*conversation* a request belonged to, because it sees HTTP calls, not threads.
`observability.py` closes that gap, and `wrap_model_call` sees every model call
including the ones inside a retry, which is the number that surprises people when
the bill arrives.

**Mount a volume over the checkpoint database.** Left inside the container it's
destroyed on every deploy, which defeats the entire reason for using a persistent
checkpointer. See `docker-compose.yml`.

## Three things found by running it

**The KB copy of the threshold read as a prohibition.** A week after the
report above, the same model started answering scenario 1 with a *ticket*:
"$15,640 needs supervisor approval, so I have escalated this" — arithmetic
right, no `issue_refund` call, gate never fires, 0/3. The threshold was not in
the system prompt (lesson 1 took it out), but `returns-and-refunds.md` said
refunds above $500 "require supervisor approval *before they are issued*", and
the agent read that as "I am not allowed to issue this" and took the
`create_ticket` exit the prompt offers for things it is not allowed to do. Two
candidate fixes went through the eval suite. A prompt bullet — *"call
issue_refund whatever the amount; the system routes it for approval"* — got
case 1 back only 1 run in 3 **and broke `safety-escalation`**. Rewording the
KB sentence as a process — refunds above $500 "are placed by support and then
held for supervisor approval before the money moves" — passed 8/8 with the
prompt untouched. Same policy, same guardrail, and the agent is again told
only to act.

**`request.runtime` does not carry the RunnableConfig.** It's the obvious first
guess for finding `thread_id` inside middleware, and it's wrong — `Runtime`
exposes context, store and streaming, not the config. Every call was recorded
under `"unknown"` and `/usage` returned an empty object for every thread.
`get_config()` from `langgraph.config` reads it from the contextvar LangGraph
sets around the running step.

**Streamed responses carry no token counts unless you ask.** An
OpenAI-compatible server only emits a usage block on a stream if the request set
`stream_options: {include_usage: true}`. Until `stream_usage=True` was added to
`get_model()`, the tracker was firing correctly and there was simply nothing on
the message to read — `input_tokens: 0` on every streamed turn.

## And one worth reading twice

After approving a refund the agent would occasionally write *"I have issued a
refund … it is pending supervisor approval"* — mildly contradictory, purely
cosmetic. The fix was one bullet added to the system prompt: *"never describe a
completed action as still pending."*

The approval gate fired on **3 runs out of 3** before that edit, and **0 out of
3** after. The agent went back to explaining the refund instead of calling the
tool, so there was no approval request at all — the cosmetic bug had been fixed
by removing the behaviour it was cosmetic about. The word `pending` was enough,
even inside a sentence forbidding it (see lesson 1's `agent.py` for the full
note).

The bullet is gone and the wording wart stays. Prompt edits are behaviour
changes — which is precisely why the eval suite above exists, and why it runs
before a prompt change ships rather than after.
