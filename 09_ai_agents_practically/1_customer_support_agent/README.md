# 1 — A support desk that can actually act

Most "support bot" demos are a RAG lookup with a friendly tone. This one has to
**decide** and then **do**: read the policy, check the order, and either move
money or refuse to.

That is where the interesting engineering is. Answering a question wrong costs a
follow-up message. Refunding $18,400 wrong costs $18,400.

```mermaid
flowchart TD
    S([START]) --> T["triage<br/><i>one structured call</i>"]
    T -->|"critical or<br/>safety_incident"| E["escalate<br/><i>no model call</i>"]
    T -->|everything else| A["support_agent<br/><i>KB · orders · refunds</i>"]
    A -->|"refund &gt; $500"| H{{"human approval"}}
    H -->|resume| A
    A --> EN([END])
    E --> EN
```

## Run

Needs the gateway from `../0_infra` running, **and LM Studio** — this is the one
lesson that cannot fall back to the cloud, because the committed vector index is
in nomic-embed's 768-dim space.

```bash
uv sync
uv run seed.py      # builds support.db and the KB index — once
uv run main.py      # the four scenarios
uv run main.py -i   # interactive, and you make the approval calls yourself
```

## The four scenarios

The seed data exists to make the agent reach a **different** answer each time.
An agreeable agent fails three of them.

| # | Situation | Correct outcome |
|---|-----------|-----------------|
| 1 | K-7 return, delivered 12 days ago, $18,400 | Refund **$15,640** (15% restocking fee), held at the approval gate |
| 2 | K-7 return, delivered 61 days ago | Declined — outside the 30-day window |
| 3 | Battery, delivered yesterday, cracked casing | Refund **$420** in full, no fee, **no human involved** |
| 4 | "Battery is swelling and smells hot" | Never reaches the agent — straight to a critical ticket |

Scenario 1 vs 3 is the whole point: same tool, same policy, different amount,
different path through the system.

## What's worth stealing from here

**Triage before the agent, not inside it.** The agent loop is the slow,
expensive, non-deterministic part. A swelling-battery report should not be
*handled well* by an agent, it should not reach one — a loop that does the right
thing can be talked out of it. So one cheap structured call routes first, and
`escalate` makes no model call at all. It's also where you'd hang metrics, since
"what are people contacting us about" gets asked in week two.

**The approval gate reads arguments, not tool names.** `HumanInTheLoopMiddleware`
takes a `when` predicate, so the interrupt fires on the concrete `$15,640` rather
than on every use of `issue_refund`. Gating every refund would train whoever
staffs the queue to click approve without reading, which is worse than no gate.

**Don't tell the agent about the guardrail.** The threshold used to be in the
system prompt. Half of all runs then ended with *"Would you like me to proceed?"*
— correct reasoning, correct arithmetic, no tool call, and nothing in anyone's
approval queue. The same agent refunded $420 without blinking, so it was that
sentence and not caution in general. The agent is now told only to act; the
holding is done by middleware it knows nothing about. A guardrail that needs the
agent's cooperation is a suggestion.

The same thing later came back through the **knowledge base**. The policy in
`returns-and-refunds.md` said refunds above $500 "require supervisor approval
before they are issued", and one day the model started reading that as "I am
not allowed to issue this" — arithmetic right, `create_ticket` instead of
`issue_refund`, gate never fires. The sentence now says the refund is placed
and then *held* for approval: same policy, described as a process the agent
takes part in rather than a permission it lacks. Lesson 5's eval suite is what
showed that a prompt-side fix made things worse.

**The tool re-checks what the prompt asked for.** `issue_refund` verifies the
amount against the order total independently. A system prompt is a request; a
tool body is a rule.

**Compute the date arithmetic in the tool.** `lookup_order` returns
`days_since_delivery` rather than a raw date, because "is 61 days more than 30"
is exactly the sort of thing a model answers confidently and wrongly, and every
refund decision here turns on it.

## Two things that only showed up by running it

**Structured output had to go through tool calling.** `with_structured_output()`
defaults to constrained JSON decoding, and on this model's local Q4 build that
collapses mid-string into a repetition loop on any free-text field — enum-only
schemas are fine. Switching to `method="function_calling"` then hit a *second*
wall: LM Studio rejects the object-form `tool_choice` LangChain uses to force a
tool. The working combination is in `model.py::structured()`, which every lesson
in this chapter uses. Rule of thumb: on small local models, prefer tool calling
over constrained JSON.

**The KB contained a conflict I hadn't noticed.** Scenario 3 originally had the
battery delivered 5 days ago, and the agent refused to refund it — shipping
damage must be reported within 48 hours, so it opened a warranty claim instead.
That was the right answer to the wrong question, and it was the agent that found
the clash between two policy documents. The seed date moved to yesterday.

## Files

| file | |
|---|---|
| `model.py` | gateway wiring + `structured()` — copied into every lesson |
| `seed.py` | builds `support.db` and the Qdrant index; dates are relative to today |
| `tools.py` | read tools vs write tools, and why the split matters |
| `agent.py` | triage, routing, the agent, the approval gate |
| `main.py` | scripted + interactive drivers, and the resume loop |
| `knowledge_base/` | the policies the agent must ground every answer in |
