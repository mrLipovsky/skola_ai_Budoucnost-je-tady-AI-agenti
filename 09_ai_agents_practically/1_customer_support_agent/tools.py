"""The agent's hands.

Two kinds of tool live here and it is worth noticing the difference, because
the whole design of the lesson follows from it:

  READ tools   (search_knowledge_base, lookup_order, get_customer_orders)
      Safe. Wrong answer costs a follow-up question. No approval, no limits.

  WRITE tools  (issue_refund, create_ticket)
      Change the world. `issue_refund` moves real money, so it is the one
      gated by human approval in agent.py.

A tool's docstring is not documentation, it is PROMPT - it is what the model
reads to decide whether to call this. Vague docstrings are the single most
common cause of "the agent won't use my tool".
"""

import sqlite3
from datetime import date
from pathlib import Path

from langchain_core.tools import tool
from langchain_qdrant import QdrantVectorStore

from model import get_embeddings

HERE = Path(__file__).parent
DB_PATH = HERE / "support.db"
QDRANT_PATH = HERE / "qdrant_db"
COLLECTION = "helix_support_kb"

# Support may issue this much without asking anyone. Above it, a human decides.
# The same number is written down in returns-and-refunds.md, and it is written
# down twice ON PURPOSE: the KB copy is what the agent can EXPLAIN to a
# customer, this one is what the system ENFORCES. Never rely on the first.
REFUND_APPROVAL_THRESHOLD_USD = 500.0

_vector_store: QdrantVectorStore | None = None


def _kb() -> QdrantVectorStore:
    """Open the embedded Qdrant index once and keep it.

    Embedded Qdrant takes a file lock on the directory, so a second store
    object in the same process is not just wasteful, it fails.
    """
    global _vector_store
    if _vector_store is None:
        if not QDRANT_PATH.exists():
            raise SystemExit("No knowledge base index. Run: uv run seed.py")
        _vector_store = QdrantVectorStore.from_existing_collection(
            embedding=get_embeddings(),
            path=str(QDRANT_PATH),
            collection_name=COLLECTION,
        )
    return _vector_store


def close_kb() -> None:
    """Release the Qdrant file lock (avoids a noisy shutdown warning)."""
    global _vector_store
    if _vector_store is not None:
        _vector_store.client.close()
        _vector_store = None


def _query(sql: str, params: tuple = ()) -> list[dict]:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


# ---------------------------------------------------------------------------
# READ
# ---------------------------------------------------------------------------


@tool
def search_knowledge_base(query: str) -> str:
    """Search Helix Robotics policy and product documentation.

    Use this for ANY question about returns, refunds, warranty, shipping times,
    battery restrictions, error codes or K-7 specifications. Always search
    before stating a policy - do not answer policy questions from memory.

    Args:
        query: What you want to know, as a natural-language question.
    """
    hits = _kb().similarity_search(query, k=4)
    if not hits:
        return "Nothing in the knowledge base matched."
    return "\n\n---\n\n".join(
        f"[{h.metadata.get('source')} > {h.metadata.get('section', '-')}]\n{h.page_content}"
        for h in hits
    )


@tool
def lookup_order(order_id: str) -> dict:
    """Look up one order by its id, including how long ago it was delivered.

    Use this whenever a customer mentions an order number. The
    `days_since_delivery` field is what return-window questions turn on -
    prefer it over doing date arithmetic yourself.

    Args:
        order_id: The order id, e.g. 'ORD-1042'.
    """
    rows = _query("SELECT * FROM orders WHERE order_id = ?", (order_id.strip().upper(),))
    if not rows:
        return {"found": False, "order_id": order_id}

    order = rows[0]
    order["items"] = _query(
        "SELECT sku, description, qty, unit_usd FROM order_items WHERE order_id = ?",
        (order["order_id"],),
    )
    # Computed here rather than left to the model. Date arithmetic is exactly
    # the kind of thing an LLM does confidently and wrongly, and every refund
    # decision in this lesson depends on the answer.
    if order["delivered_at"]:
        delivered = date.fromisoformat(order["delivered_at"])
        order["days_since_delivery"] = (date.today() - delivered).days
    else:
        order["days_since_delivery"] = None

    order["refunds_already_issued"] = _query(
        "SELECT amount_usd, reason, issued_at FROM refunds WHERE order_id = ?",
        (order["order_id"],),
    )
    return order


@tool
def get_customer_orders(email: str) -> list[dict]:
    """List every order belonging to a customer, newest first.

    Use this when the customer does not know their order number.

    Args:
        email: The customer's email address.
    """
    return _query(
        "SELECT order_id, status, total_usd, ordered_at, delivered_at "
        "FROM orders WHERE email = ? ORDER BY ordered_at DESC",
        (email.strip().lower(),),
    )


# ---------------------------------------------------------------------------
# WRITE
# ---------------------------------------------------------------------------


@tool
def issue_refund(order_id: str, amount_usd: float, reason: str) -> dict:
    """Issue a refund against an order. This moves real money.

    Only call this after you have checked the order with lookup_order AND
    confirmed the refund is allowed by the returns policy. Refunds above
    $500 are held for human approval before they execute.

    Args:
        order_id: The order to refund, e.g. 'ORD-1042'.
        amount_usd: Amount in USD. Must not exceed the order total.
        reason: Short justification, quoting the policy that permits it.
    """
    rows = _query("SELECT * FROM orders WHERE order_id = ?", (order_id.strip().upper(),))
    if not rows:
        return {"ok": False, "error": f"No such order: {order_id}"}
    order = rows[0]

    # The tool re-checks what the prompt already asked for. That redundancy is
    # deliberate: a system prompt is a request and a tool body is a rule. If
    # the model hallucinates a $50,000 refund on an $18,400 order, this is what
    # stops it - and the error goes back into the conversation, so the agent
    # gets to explain the failure instead of silently doing the wrong thing.
    already = sum(r["amount_usd"] for r in _query(
        "SELECT amount_usd FROM refunds WHERE order_id = ?", (order["order_id"],)))
    if amount_usd <= 0:
        return {"ok": False, "error": "Refund amount must be positive."}
    if already + amount_usd > order["total_usd"]:
        return {
            "ok": False,
            "error": f"Refund would exceed the order total. Order total is "
                     f"${order['total_usd']:.2f} and ${already:.2f} has already been refunded.",
        }

    con = sqlite3.connect(DB_PATH)
    con.execute(
        "INSERT INTO refunds (order_id, amount_usd, reason, issued_at) VALUES (?,?,?,?)",
        (order["order_id"], amount_usd, reason, date.today().isoformat()),
    )
    con.commit()
    con.close()
    return {
        "ok": True,
        "order_id": order["order_id"],
        "amount_usd": amount_usd,
        "message": f"Refund of ${amount_usd:.2f} issued against {order['order_id']}.",
    }


@tool
def create_ticket(email: str, subject: str, body: str, priority: str) -> dict:
    """Hand this conversation to a human engineer.

    Use this when the knowledge base does not answer the question, when the
    customer asks for something you are not allowed to do, or for anything
    involving fire, smoke, swelling batteries, injury, property damage, or a
    request from a regulator or insurer.

    Args:
        email: The customer's email address.
        subject: One-line summary.
        body: What the customer needs and what you already checked.
        priority: One of 'low', 'normal', 'high', 'critical'.
    """
    con = sqlite3.connect(DB_PATH)
    cur = con.execute(
        "INSERT INTO tickets (email, subject, body, priority, created_at) VALUES (?,?,?,?,?)",
        (email, subject, body, priority, date.today().isoformat()),
    )
    con.commit()
    ticket_id = cur.lastrowid
    con.close()
    return {"ok": True, "ticket_id": ticket_id, "priority": priority}


READ_TOOLS = [search_knowledge_base, lookup_order, get_customer_orders]
WRITE_TOOLS = [issue_refund, create_ticket]
ALL_TOOLS = READ_TOOLS + WRITE_TOOLS
