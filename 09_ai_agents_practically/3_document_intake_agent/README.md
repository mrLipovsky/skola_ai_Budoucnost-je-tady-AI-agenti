# 3 — Invoice intake, eight at a time

Accounts payable. A folder of supplier invoices arrives, and each one has to be
read, checked against the purchase orders, and routed: pay it, ask a human, or
stop.

This is the shape most "AI automation" work actually takes in a business —
batch, boring, and unforgiving about arithmetic.

```mermaid
flowchart TD
    S([START]) --> D[discover]
    D -.->|Send| P1["process_document<br/>INV-2201"]
    D -.->|Send| P2["process_document<br/>…"]
    D -.->|Send| P3["process_document<br/>INV-2208"]
    P1 --> CO
    P2 --> CO
    P3 --> CO["collate<br/><i>duplicates, totals</i>"]
    CO -->|all decided| PO
    CO -->|"3 need a human"| R{{"review<br/><i>one interrupt</i>"}}
    R --> PO["post<br/><i>ledger · exceptions · audit</i>"]
    PO --> EN([END])
```

Extraction and single-document validation happen inside each parallel branch.
`collate` is the barrier — anything that needs the whole batch (duplicates,
totals) can only happen there.

## Run

Needs the gateway from `../0_infra`. No seeding — the inbox is committed.

```bash
uv sync
uv run main.py      # scripted verdicts, runs unattended
uv run main.py -i   # you work the review queue
```

## The inbox

Eight documents, six outcomes. Each defect is a different *kind* of defect,
because a batch of near-identical happy-path invoices proves nothing.

| file | what's wrong with it | outcome |
|------|----------------------|---------|
| INV-2201 | nothing, $1,702 | **auto-approved** |
| INV-2202 | nothing, but $12,400 is over the limit | review → approved |
| INV-2203 | line items sum to 7,760; invoice says 7,860 | **rejected** — arithmetic |
| INV-2204 | quotes PO-9903, which doesn't exist | **rejected** — no such PO |
| INV-2205 | byte-identical resend of INV-2201 | **rejected** — duplicate |
| INV-2206 | nothing, $2,777 | **auto-approved** |
| INV-2207 | no PO number anywhere on it | review → rejected |
| INV-2208 | correct, but billed in EUR | review → approved |

Result: 4 paid, 4 stopped, and a human looked at exactly 3 of the 8.

## What's worth stealing from here

**The model extracts; the code decides.** Reading a total off a badly-spaced
scan is hard, and the model is good at it. Deciding whether 5,760 + 780 + 1,220
equals the printed 7,860 is arithmetic, and there is no reason to ask a language
model to do arithmetic when `sum()` is right there and cannot be wrong. Every
rule in `rules.py` is plain Python over the extracted object — so the decisions
are identical on every run, testable without a model, and when Finance asks why
something was rejected the answer is a line number.

The extraction prompt has to say this out loud, too: *"If the invoice's own
arithmetic is wrong, extract the wrong numbers."* A helpful model will otherwise
quietly fix the total on its way past, and the defect you were trying to catch
disappears before the check runs.

**Cross-document checks cannot live in the parallel stage.** INV-2205 is a
duplicate of INV-2201 — but with `Send` fan-out there is *no guaranteed order*,
so "have I seen this invoice number before?" asked inside a branch gets a
different answer depending on which branch ran first. It could flag either copy,
or neither, or both. Duplicate detection has to happen after the barrier, in
`collate`, where the whole batch is visible.

> A map stage may only ask questions about its own item. Anything about the
> *set* belongs to the reduce.

**One interrupt for the batch, not one per document.** Eight interrupts means
eight context switches to process eight invoices. A clerk wants the queue: here
are the three that need you, here's why each stopped. Note also what *isn't* in
the queue — the five the rules already settled never appear. Attention is the
scarce resource in an approval workflow, and spending it on decided cases is how
a review step becomes a rubber stamp.

**One bad document must not fail the batch.** `process_document` returns a
`Decision` describing its own failure rather than raising. A batch job that is
all-or-nothing gets run less and less often until it isn't run at all.

**Write the audit trail.** `output/audit/*.json` holds what was extracted *and*
every rule that fired, per document. When someone asks in March why a $12,400
invoice was paid in July, "the agent decided to" is not an answer.

## Two bugs found by running it

**`tool_choice="required"` is a request, not a requirement.** On all 8 documents
the model ignored the bound tool completely and replied with a ```json fence in
the message body — `finish_reason="stop"`, no tool call, no error, and perfectly
correct JSON sitting there unparsed. The task looked like "produce JSON", so it
produced JSON. `model.py::structured()` now accepts either channel and validates
both against the same Pydantic model. Be strict about the *shape* you accept and
liberal about the *channel* it arrives on.

**The batch total added EUR to USD.** The first version summed `invoice.total`
across approved invoices and printed it with a dollar sign: `$21,774.00`, a
number that is not a quantity of anything. Nothing in the pipeline was wrong —
the currency was extracted correctly, the rule flagged it, a human approved it
knowingly. The error was purely in the *reporting*, which is where this class of
bug usually lives and where nobody looks for it.
