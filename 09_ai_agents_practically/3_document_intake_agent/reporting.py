"""The artefacts a finance team actually needs at the end of a batch.

Three files, because three different people ask three different questions:

    ledger.csv      what do we pay, and against which PO   (the AP clerk)
    exceptions.md   what did not go through, and why       (the buyer)
    audit/*.json    what did the system see and decide     (the auditor)

The audit trail is the one that gets skipped and the one that matters most.
When someone asks in March why a $12,400 invoice was paid in July, "the agent
decided to" is not an answer. One JSON file per document, holding the
extracted fields AND every rule that fired, is.
"""

import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
OUTPUT = HERE / "output"


def write_outputs(decisions: list, summary: dict) -> None:
    OUTPUT.mkdir(exist_ok=True)
    audit_dir = OUTPUT / "audit"
    audit_dir.mkdir(exist_ok=True)

    # --- the payment run ---------------------------------------------------
    with (OUTPUT / "ledger.csv").open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["source_file", "vendor", "invoice_number", "invoice_date",
             "po_number", "currency", "total", "route"]
        )
        for d in sorted(decisions, key=lambda d: d.source_file):
            if d.outcome != "approve" or d.invoice is None:
                continue
            inv = d.invoice
            route = "auto" if not d.notes else "approved by human"
            writer.writerow([
                d.source_file, inv.vendor_name, inv.invoice_number, inv.invoice_date,
                inv.po_number or "", inv.currency, f"{inv.total:.2f}", route,
            ])

    # --- what did not go through -------------------------------------------
    lines = ["# Exceptions", ""]
    for d in sorted(decisions, key=lambda d: d.source_file):
        if d.outcome == "approve":
            continue
        inv = d.invoice
        title = f"{inv.vendor_name} {inv.invoice_number}" if inv else "unreadable"
        lines.append(f"## {d.source_file} — {title}")
        if inv:
            lines.append(f"- Total: {inv.total:.2f} {inv.currency}")
            lines.append(f"- PO: {inv.po_number or '(none stated)'}")
        for failure in d.failures:
            lines.append(f"- **BLOCKED** {failure}")
        for note in d.notes:
            lines.append(f"- {note}")
        lines.append("")
    (OUTPUT / "exceptions.md").write_text("\n".join(lines))

    # --- the audit trail ---------------------------------------------------
    for d in decisions:
        record = {
            "source_file": d.source_file,
            "outcome": d.outcome,
            "failures": d.failures,
            "notes": d.notes,
            "extracted": d.invoice.model_dump() if d.invoice else None,
        }
        (audit_dir / f"{Path(d.source_file).stem}.json").write_text(
            json.dumps(record, indent=2)
        )

    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2))
