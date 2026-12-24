"""What an invoice is, and what makes one payable.

>> THE DIVISION OF LABOUR THIS FILE EXISTS TO ENFORCE:
>>
>>     the model EXTRACTS          -> what does this document say?
>>     the code   DECIDES          -> may we pay it?
>>
>> Reading a total off a badly formatted invoice is genuinely hard and a model
>> is very good at it. Deciding whether 5760 + 780 + 1220 equals the stated
>> 7860 is arithmetic, and arithmetic is not a thing to ask a language model
>> to do when `sum()` is available and cannot be wrong.
>>
>> Every rule below is therefore plain Python over the extracted object. None
>> of them are in a prompt. That has three consequences worth wanting: the
>> decisions are identical on every run, they are unit-testable without a
>> model, and when Finance asks "why was this rejected" the answer is a line
>> number rather than a paragraph about temperature.
"""

import csv
from pathlib import Path

from pydantic import BaseModel, Field

HERE = Path(__file__).parent
PO_FILE = HERE / "reference" / "purchase_orders.csv"

# Below this, a fully-passing invoice is paid without anyone looking at it.
AUTO_APPROVE_LIMIT_USD = 5000.00

# We only pay in USD without a human. Anything else needs an FX decision.
ACCEPTED_CURRENCY = "USD"

# Line items are extracted to the cent; totals are compared with a tolerance
# because suppliers round differently and a 1-cent difference is not fraud.
TOLERANCE = 0.02


class LineItem(BaseModel):
    description: str
    quantity: float
    unit_price: float
    amount: float = Field(description="quantity * unit_price, as printed on the invoice")


class Invoice(BaseModel):
    """The fields we need off the page. Nothing more.

    Every field is one an actual accounts-payable check depends on. Extracting
    more - addresses, bank details, VAT numbers - costs tokens, invites
    hallucination, and buys nothing, because no rule below reads them.
    """

    invoice_number: str
    vendor_name: str
    invoice_date: str = Field(description="ISO format YYYY-MM-DD")
    po_number: str | None = Field(
        default=None,
        description="The purchase order reference like 'PO-4417', or null if the "
                    "invoice does not state one. Do not invent one.",
    )
    currency: str = Field(description="Three-letter code, e.g. USD or EUR")
    line_items: list[LineItem]
    subtotal: float
    tax: float
    total: float


class Decision(BaseModel):
    """The outcome for one document."""

    source_file: str
    invoice: Invoice | None = None
    outcome: str = "reject"          # approve | review | reject
    failures: list[str] = []
    notes: list[str] = []


def load_purchase_orders() -> dict[str, dict]:
    with PO_FILE.open() as fh:
        return {row["po_number"]: row for row in csv.DictReader(fh)}


def check_invoice(invoice: Invoice, purchase_orders: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Every rule that can be decided from ONE document.

    Returns (failures, notes). A failure blocks payment; a note routes it to a
    human without saying it is wrong.
    """
    failures: list[str] = []
    notes: list[str] = []

    # --- arithmetic -------------------------------------------------------
    # The most common real defect in AP, and the one an LLM is least suited
    # to catching, because a wrong total looks exactly as plausible as a
    # right one.
    line_sum = sum(item.amount for item in invoice.line_items)
    if abs(line_sum - invoice.subtotal) > TOLERANCE:
        failures.append(
            f"Line items total {line_sum:.2f} but the invoice states a subtotal "
            f"of {invoice.subtotal:.2f} (difference {line_sum - invoice.subtotal:+.2f})."
        )

    if abs(invoice.subtotal + invoice.tax - invoice.total) > TOLERANCE:
        failures.append(
            f"Subtotal {invoice.subtotal:.2f} plus tax {invoice.tax:.2f} does not "
            f"equal the stated total {invoice.total:.2f}."
        )

    for item in invoice.line_items:
        expected = item.quantity * item.unit_price
        if abs(expected - item.amount) > TOLERANCE:
            failures.append(
                f"Line '{item.description[:40]}': {item.quantity} x {item.unit_price:.2f} "
                f"= {expected:.2f}, but the line shows {item.amount:.2f}."
            )

    # --- purchase order ---------------------------------------------------
    if invoice.po_number is None:
        notes.append("No purchase order referenced - needs a buyer to match it.")
    elif invoice.po_number not in purchase_orders:
        failures.append(f"Purchase order {invoice.po_number} does not exist.")
    else:
        po = purchase_orders[invoice.po_number]
        if po["status"] != "open":
            failures.append(
                f"Purchase order {invoice.po_number} is {po['status']}, not open."
            )
        if invoice.total > float(po["authorised_usd"]) + TOLERANCE:
            failures.append(
                f"Invoice total {invoice.total:.2f} exceeds the amount authorised on "
                f"{invoice.po_number} ({float(po['authorised_usd']):.2f})."
            )

    # --- currency ---------------------------------------------------------
    if invoice.currency.upper() != ACCEPTED_CURRENCY:
        notes.append(
            f"Invoice is in {invoice.currency.upper()}, not {ACCEPTED_CURRENCY} - "
            f"needs an FX rate before it can be posted."
        )

    # --- value ------------------------------------------------------------
    if invoice.total > AUTO_APPROVE_LIMIT_USD:
        notes.append(
            f"Total {invoice.total:.2f} is above the {AUTO_APPROVE_LIMIT_USD:.2f} "
            f"auto-approval limit."
        )

    return failures, notes


def decide(failures: list[str], notes: list[str]) -> str:
    """failures -> reject, notes -> review, neither -> approve."""
    if failures:
        return "reject"
    if notes:
        return "review"
    return "approve"


def summarise(decisions: list["Decision"]) -> dict:
    """Batch totals.

    >> THE PER-CURRENCY SPLIT IS A BUG FIX, NOT A FLOURISH. The first version
    >> of this summed `d.invoice.total` across approved invoices and printed
    >> the result with a dollar sign. INV-2208 is billed in EUR, so the batch
    >> total came out as "$21,774.00" - a number that is not a quantity of
    >> anything, arrived at by adding 4,895 EUR to 16,879 USD.
    >>
    >> It is worth noticing that nothing in the system was wrong: the currency
    >> was extracted correctly, the rule flagged it, a human approved it
    >> knowingly. The error was entirely in the REPORTING, which is where this
    >> class of mistake usually lives and where nobody looks for it.
    """
    approved = [d for d in decisions if d.outcome == "approve" and d.invoice is not None]

    by_currency: dict[str, float] = {}
    for d in approved:
        code = d.invoice.currency.upper()
        by_currency[code] = by_currency.get(code, 0.0) + d.invoice.total

    return {
        "total": len(decisions),
        "approve": sum(1 for d in decisions if d.outcome == "approve"),
        "review": sum(1 for d in decisions if d.outcome == "review"),
        "reject": sum(1 for d in decisions if d.outcome == "reject"),
        "approved_value_by_currency": {k: round(v, 2) for k, v in sorted(by_currency.items())},
    }
