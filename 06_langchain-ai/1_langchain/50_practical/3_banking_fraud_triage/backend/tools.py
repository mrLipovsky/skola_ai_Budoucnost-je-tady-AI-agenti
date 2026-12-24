"""Tools of the fraud triage agent.

Five tools only READ (core banking, card system, login logs, merchant list).
Two tools WRITE: block_card and close_alert. agent.py puts block_card behind
a human approval - an analyst must say yes before a card is blocked.
In a bank these are API calls. Here the data is data/bank.json.
"""

import json
from pathlib import Path

from langchain.tools import tool

BANK = json.loads((Path(__file__).parent / "data" / "bank.json").read_text())


@tool
def get_alert(alert_id: str) -> dict:
    """Get a fraud alert from the monitoring system: the rule that fired,
    its score (0-100), the customer, the card and the flagged transactions."""
    alert = BANK["alerts"].get(alert_id)
    if alert is None:
        return {"error": f"No alert {alert_id}"}
    return {"alert_id": alert_id, **alert}


@tool
def get_customer_profile(customer_id: str) -> dict:
    """Get the customer: home city, usual device, travel notice, tenure."""
    return BANK["customers"].get(customer_id, {"error": f"No customer {customer_id}"})


@tool
def get_recent_transactions(card_id: str) -> dict:
    """Get the last card transactions with merchant names, and the normal
    behaviour of the card (usual countries, average amount)."""
    flagged = {t for a in BANK["alerts"].values() for t in a["flagged_transactions"]}
    rows = [
        {**t, "merchant": BANK["merchants"][t["merchant_id"]]["name"], "flagged": t["id"] in flagged}
        for t in BANK["transactions"].get(card_id, [])
    ]
    normal = [r for r in rows if not r["flagged"]]
    # the baseline is computed here, in code - the model does not do maths
    return {
        "card_id": card_id,
        "transactions": rows,
        "baseline": {
            "usual_countries": sorted({r["country"] for r in normal}),
            "average_amount_eur": round(sum(r["amount_eur"] for r in normal) / max(len(normal), 1), 2),
            "largest_amount_eur": max((r["amount_eur"] for r in normal), default=0),
        },
    }


@tool
def get_login_events(customer_id: str) -> list[dict]:
    """Get the recent online-banking logins: device, IP country, event."""
    return BANK["logins"].get(customer_id, [])


@tool
def check_merchant(merchant_id: str) -> dict:
    """Check a merchant: category, country, and if it is on the bank's risk list."""
    return BANK["merchants"].get(merchant_id, {"error": f"No merchant {merchant_id}"})


@tool
def block_card(card_id: str, reason: str) -> str:
    """Block a card at once. The customer cannot pay until a new card arrives.
    Needs approval by a fraud analyst."""
    BANK["cards"][card_id]["status"] = "blocked"
    return f"Card {card_id} is BLOCKED. Reason: {reason}. A replacement card is ordered."


@tool
def close_alert(alert_id: str, resolution: str) -> str:
    """Close an alert as a false positive, when the activity is genuine.

    Args:
        alert_id: The alert to close.
        resolution: One sentence why the activity is genuine.
    """
    BANK["alerts"][alert_id]["status"] = "closed"
    return f"Alert {alert_id} closed as false positive: {resolution}"


TOOLS = [
    get_alert,
    get_customer_profile,
    get_recent_transactions,
    get_login_events,
    check_merchant,
    block_card,
    close_alert,
]
