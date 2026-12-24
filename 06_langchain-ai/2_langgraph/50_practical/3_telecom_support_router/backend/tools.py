"""The tools of the three departments. Each department agent gets only its own.

Who the customer is comes from the login, never from the model: every tool
reads `customer_id` from the run's config (the model sees no such argument).
The rules with money in them are plain code: the credit limit, the roaming
price, the cheapest plan that fits.
"""

import json
from pathlib import Path

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

import crm

DATA = json.loads((Path(__file__).parent / "data" / "telecom.json").read_text())
CREDIT_LIMIT_EUR = 10  # a bigger goodwill credit needs a person
TODAY = "2026-10-23"  # the demo data is from this day - the model does not know the date


def _customer(config: RunnableConfig) -> tuple[str, dict]:
    customer_id = config["configurable"]["customer_id"]
    return customer_id, DATA["customers"][customer_id]


# --- billing ---------------------------------------------------------------------


@tool
def get_invoice(month: str, config: RunnableConfig) -> dict:
    """The invoice lines of one month, for example month='2026-10'."""
    _, customer = _customer(config)
    lines = customer["invoices"].get(month)
    if lines is None:
        return {"error": f"No invoice for {month}. Months: {', '.join(customer['invoices'])}"}
    return {"month": month, "lines": lines, "total_eur": round(sum(line["eur"] for line in lines), 2)}


@tool
def roaming_rules(country_code: str) -> dict:
    """Is data in this country free like at home (EU/EEA) or charged? country_code like 'CH' or 'DE'."""
    code = country_code.upper()
    if code in DATA["roaming"]["eu_eea"]:
        return {"country": code, "eu_eea": True, "data": "the same as at home (EU roaming rules)"}
    return {"country": code, "eu_eea": False, "data_eur_per_mb": DATA["roaming"]["outside_eu_eea_eur_per_mb"],
            "note": DATA["roaming"]["note"]}


@tool
def credit_account(amount_eur: float, reason: str, config: RunnableConfig) -> dict:
    """Give the customer a goodwill credit on the next invoice."""
    customer_id, _ = _customer(config)
    if amount_eur > CREDIT_LIMIT_EUR:
        return {"credited": False, "rule": f"Credits above {CREDIT_LIMIT_EUR} EUR need a person. "
                                           f"Offer {CREDIT_LIMIT_EUR} EUR, or a colleague."}
    if crm.actions(customer_id, "credit"):
        return {"credited": False, "rule": "This customer already got a goodwill credit."}
    credit_id = crm.record(customer_id, "credit", {"amount_eur": amount_eur, "reason": reason})
    return {"credited": True, "credit_id": credit_id, "amount_eur": amount_eur}


# --- tech --------------------------------------------------------------------------


@tool
def check_outage(config: RunnableConfig) -> dict:
    """Is there a network outage where the customer lives?"""
    _, customer = _customer(config)
    outage = DATA["outages"].get(customer["postcode"])
    return {"postcode": customer["postcode"], "outage": outage}


@tool
def line_status(config: RunnableConfig) -> dict:
    """The state of the customer's own line and data profile."""
    _, customer = _customer(config)
    return {"msisdn": customer["msisdn"]} | customer["line"]


@tool
def reset_data_profile(config: RunnableConfig) -> dict:
    """Send a fresh data profile to the customer's phone. Use it only when line_status says 'corrupted'."""
    customer_id, customer = _customer(config)
    if customer["line"]["data_profile"] != "corrupted":
        return {"reset": False, "rule": "The profile is fine - a reset does not help."}
    reset_id = crm.record(customer_id, "reset", {"msisdn": customer["msisdn"]})
    return {"reset": True, "reset_id": reset_id, "next_step": "Restart the phone in 2 minutes."}


# --- sales -------------------------------------------------------------------------


@tool
def best_plan(config: RunnableConfig) -> dict:
    """The cheapest plan that fits the customer's data use of the last 3 months, with 10 % to spare."""
    _, customer = _customer(config)
    need = max(customer["usage_gb"].values()) * 1.1
    fitting = [p for p in DATA["plans"] if p["data_gb"] is None or p["data_gb"] >= need]
    best = min(fitting, key=lambda p: p["eur"])
    current = next(p for p in DATA["plans"] if p["name"] == customer["plan"])
    change = round(best["eur"] - current["eur"], 2)
    # the sentence comes from code: a bare -7.0 the model read as "saves 7 EUR"
    if best is current:
        verdict = f"{current['name']} already fits best. No change."
    elif change < 0:
        verdict = f"{best['name']} is enough and costs {-change:.2f} EUR LESS per month."
    else:
        verdict = f"{current['name']} is too small for this use. {best['name']} costs {change:.2f} EUR MORE per month."
    return {"usage_gb_last_3_months": customer["usage_gb"], "current": current, "best": best, "verdict": verdict}


@tool
def change_plan(plan_name: str, config: RunnableConfig) -> dict:
    """Switch the customer to another plan from the next month. Only after the customer said yes."""
    customer_id, customer = _customer(config)
    plan = next((p for p in DATA["plans"] if p["name"] == plan_name), None)
    if plan is None:
        return {"changed": False, "error": f"No plan '{plan_name}'."}
    change_id = crm.record(customer_id, "plan change", {"from": customer["plan"], "to": plan_name})
    return {"changed": True, "change_id": change_id, "from_next_month": plan}


BILLING = [get_invoice, roaming_rules, credit_account]
TECH = [check_outage, line_status, reset_data_profile]
SALES = [best_plan, change_plan]
