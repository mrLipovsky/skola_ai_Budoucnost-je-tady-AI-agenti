"""The hard rules of Danube Freight - plain code, no model.

The model PROPOSES a plan. This file decides if the plan is allowed. When it
is not, the graph sends the problems back to the model and lets it try again.
"""

import json
from pathlib import Path

DATA = json.loads((Path(__file__).parent / "data" / "freight.json").read_text())
SHIPMENTS = DATA["shipments"]
OPTIONS = DATA["options"]  # in real life: the carrier marketplace API, asked for this place and time
AUTO_LIMIT_EUR = DATA["auto_approve_limit_eur"]  # above this, a person signs it off
EXAMPLES = DATA["events"]


def triage(event: dict) -> str | None:
    """Why this event must go to a person at once - or None if the agent may plan it."""
    if event["code"] == "TEMP_ALARM":
        return "Temperature alarm: only the quality team can release the goods."
    return None


def check(shipment: dict, options: list[dict], plan: dict) -> list[str]:
    """Every rule the plan breaks. An empty list = the plan is allowed."""
    option = next((o for o in options if o["id"] == plan["option_id"]), None)
    if option is None:
        return [f"'{plan['option_id']}' is not one of the options. Pick an id from the list."]
    problems = []
    if option["eta"] is None:
        problems.append(f"'{option['id']}' does not deliver at all - only a person may decide that.")
    elif option["eta"] > shipment["sla"] and not shipment["late_allowed"]:
        problems.append(f"'{option['id']}' arrives {option['eta']}, after the deadline {shipment['sla']}. "
                        "This customer does not accept late delivery.")
    if option["cost_eur"] > AUTO_LIMIT_EUR:
        problems.append(f"'{option['id']}' costs {option['cost_eur']} EUR - above the {AUTO_LIMIT_EUR} EUR "
                        "the agent may spend alone.")
    if shipment["reefer"] and not option["reefer"]:
        problems.append(f"'{option['id']}' has no cooling, but the goods need it.")
    # the notes said "works until 17:00" and the model still booked 10:00 - so it is a rule now
    if option.get("home_delivery") and option["eta"][11:16] < shipment.get("at_home_after", "00:00"):
        problems.append(f"'{option['id']}' arrives at {option['eta'][11:16]}, but nobody is at home before "
                        f"{shipment['at_home_after']}.")
    if "max_weight_kg" in option and shipment.get("weight_kg", 0) > option["max_weight_kg"]:
        problems.append(f"'{option['id']}' takes at most {option['max_weight_kg']} kg; this shipment has "
                        f"{shipment['weight_kg']} kg.")
    if option["eta"] and option["eta"][11:16] not in plan["customer_message"]:
        problems.append(f"The customer message must say the new time {option['eta'][11:16]} "
                        f"on {option['eta'][:10]}.")
    return problems
