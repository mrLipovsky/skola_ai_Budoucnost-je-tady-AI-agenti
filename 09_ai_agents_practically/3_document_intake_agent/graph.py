"""Batch invoice intake: fan out, validate, collate, route.

                          ┌──────────────┐
                          │  extract     │ ×N, in parallel
    START ─▶ discover ─Send┤  + validate  │──┐
                          └──────────────┘  │
                                            ▼
                                        ┌────────┐
                                        │ collate│  cross-document checks
                                        └────────┘
                                            │
                              ┌─────────────┴──────────────┐
                       nothing to review              needs review
                              │                             │
                              │                       ┌───────────┐
                              │                       │  review   │ one interrupt,
                              │                       └───────────┘ the whole batch
                              │                             │
                              └──────────▶ post ◀───────────┘
                                            │
                                           END

TWO STRUCTURAL DECISIONS, both of which took a wrong turn first:

1. FAN OUT WITH `Send`, NOT A FOR LOOP. Eight documents that do not depend on
   each other should not be processed one after another, and `Send` is how you
   say that in LangGraph: `discover` returns a list of Sends and the runtime
   runs one branch per document. Wall-clock is the slowest document, not the
   sum of all of them.

2. CROSS-DOCUMENT CHECKS CANNOT LIVE IN THE PARALLEL STAGE. Duplicate
   detection is the obvious example and it is a genuine trap: INV-2205 is a
   duplicate of INV-2201, but with parallel branches there is NO GUARANTEED
   ORDER, so "have I seen this invoice number before?" asked inside a branch
   gets a different answer depending on which branch happened to run first -
   and could flag either copy, or neither, or both. It has to happen after the
   barrier, in `collate`, where the whole batch is visible at once.

   The general rule: a map stage may only ask questions about its own item.
   Anything about the SET belongs to the reduce.
"""

import operator
from pathlib import Path
from typing import Annotated, Literal

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt
from typing_extensions import TypedDict

from model import StructuredOutputError, get_model, structured
from rules import Decision, Invoice, check_invoice, decide, load_purchase_orders, summarise

HERE = Path(__file__).parent
INBOX = HERE / "inbox"


class IntakeState(TypedDict, total=False):
    # operator.add is what lets eight parallel branches each append their own
    # result without overwriting each other. Without a reducer, concurrent
    # writes to the same key are an error.
    decisions: Annotated[list[Decision], operator.add]
    reviewed: list[Decision]
    summary: dict


class DocumentState(TypedDict):
    """What one parallel branch receives. Just a path."""

    path: str


EXTRACT_PROMPT = """\
You extract data from supplier invoices. The text below came from a scanned
document, so the spacing is irregular.

Rules:
- Copy the numbers exactly as printed. Do not recalculate anything, do not
  correct anything, and do not make the totals agree. If the invoice's own
  arithmetic is wrong, extract the wrong numbers - a later step depends on
  seeing them as printed.
- po_number: only if the document states one. If it does not, use null. Never
  infer a PO number from the invoice number or anything else.
- currency: the currency the total is expressed in.
"""


def discover_node(state: IntakeState) -> dict:
    """Nothing clever - just list the inbox."""
    return {}


def fan_out(state: IntakeState) -> list[Send]:
    """One branch per document."""
    return [
        Send("process_document", {"path": str(p)})
        for p in sorted(INBOX.glob("*.txt"))
    ]


def process_document(state: DocumentState) -> dict:
    """Extract one invoice and apply every single-document rule.

    Note what happens on failure: the branch returns a Decision saying it
    failed, rather than raising. One unreadable document in a batch of eight
    must not take down the other seven - a batch job that is all-or-nothing
    gets run less and less often until it is not run at all.
    """
    path = Path(state["path"])
    text = path.read_text()

    try:
        invoice = structured(get_model("agent", max_tokens=8000), Invoice).invoke(
            [
                {"role": "system", "content": EXTRACT_PROMPT},
                {"role": "user", "content": text},
            ]
        )
    except StructuredOutputError as exc:
        return {
            "decisions": [
                Decision(
                    source_file=path.name,
                    outcome="reject",
                    failures=[f"Could not read this document: {exc}"],
                )
            ]
        }

    failures, notes = check_invoice(invoice, load_purchase_orders())
    return {
        "decisions": [
            Decision(
                source_file=path.name,
                invoice=invoice,
                outcome=decide(failures, notes),
                failures=failures,
                notes=notes,
            )
        ]
    }


def collate_node(state: IntakeState) -> dict:
    """The barrier. Everything that needs the whole batch happens here.

    Duplicate detection: same vendor + same invoice number = the same bill
    arriving twice, which is one of the most expensive things an AP process
    can miss. The FIRST occurrence in file order keeps its outcome; later ones
    are rejected. Deterministic order matters - two runs must not disagree
    about which copy was the duplicate.
    """
    seen: dict[tuple[str, str], str] = {}
    updated: list[Decision] = []

    for decision in sorted(state["decisions"], key=lambda d: d.source_file):
        invoice = decision.invoice
        if invoice is None:
            updated.append(decision)
            continue

        key = (invoice.vendor_name.strip().lower(), invoice.invoice_number.strip().lower())
        if key in seen:
            decision.failures.append(
                f"Duplicate of {seen[key]}: same vendor and invoice number "
                f"({invoice.invoice_number})."
            )
            decision.outcome = "reject"
        else:
            seen[key] = decision.source_file
        updated.append(decision)

    # `reviewed` is a separate key from `decisions` on purpose: `decisions`
    # has an operator.add reducer for the fan-in, so writing to it here would
    # APPEND a second copy of the batch rather than replace it.
    return {"reviewed": updated, "summary": summarise(updated)}


def route_after_collate(state: IntakeState) -> Literal["review", "post"]:
    return "review" if any(d.outcome == "review" for d in state["reviewed"]) else "post"


def review_node(state: IntakeState) -> dict:
    """One interrupt for the whole batch, not one per document.

    >> THIS IS THE DIFFERENCE BETWEEN AN APPROVAL STEP PEOPLE USE AND ONE THEY
    >> ROUTE TO A FOLDER. Interrupting per document means eight context
    >> switches to process eight invoices. A clerk wants the queue: here are
    >> the three that need you, here is why each one stopped, decide.
    >>
    >> Note also what is NOT in the queue - the five that passed or failed
    >> outright never appear. Attention is the scarce resource in an approval
    >> workflow, and spending it on cases the rules already settled is how a
    >> review step becomes a rubber stamp.
    """
    pending = [d for d in state["reviewed"] if d.outcome == "review"]

    verdicts = interrupt(
        {
            "kind": "invoice_review",
            "items": [
                {
                    "source_file": d.source_file,
                    "vendor": d.invoice.vendor_name if d.invoice else "?",
                    "invoice_number": d.invoice.invoice_number if d.invoice else "?",
                    "total": d.invoice.total if d.invoice else 0.0,
                    "currency": d.invoice.currency if d.invoice else "?",
                    "reasons": d.notes,
                }
                for d in pending
            ],
        }
    )

    by_file = {d.source_file: d for d in state["reviewed"]}
    for file_name, verdict in verdicts.items():
        decision = by_file.get(file_name)
        if decision is None:
            continue
        decision.outcome = "approve" if verdict == "approve" else "reject"
        decision.notes.append(f"Human review: {verdict}.")

    reviewed = list(by_file.values())
    return {"reviewed": reviewed, "summary": summarise(reviewed)}


def post_node(state: IntakeState) -> dict:
    """Write the outputs. Deterministic, no model call."""
    from reporting import write_outputs

    write_outputs(state["reviewed"], state["summary"])
    return {}


def build_graph(checkpointer):
    builder = StateGraph(IntakeState)
    builder.add_node("discover", discover_node)
    builder.add_node("process_document", process_document)
    builder.add_node("collate", collate_node)
    builder.add_node("review", review_node)
    builder.add_node("post", post_node)

    builder.add_edge(START, "discover")
    # The third argument lists the possible targets. It is only used to draw
    # the diagram - without it, graph.png shows `discover` connected to
    # nothing, because Send targets are computed at runtime.
    builder.add_conditional_edges("discover", fan_out, ["process_document"])
    builder.add_edge("process_document", "collate")
    builder.add_conditional_edges("collate", route_after_collate)
    builder.add_edge("review", "post")
    builder.add_edge("post", END)

    return builder.compile(checkpointer=checkpointer)
