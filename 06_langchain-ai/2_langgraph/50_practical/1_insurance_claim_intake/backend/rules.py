"""The underwriting rules, as plain code. The model never decides these.

- Is the policy active on the day of the loss, and does it cover this peril?
- How much does the insurer pay? (the estimate, up to the sum insured, minus the deductible)
- Which signals send a claim to a person? (a new policy, many claims, a duplicate ...)
- Which claims are paid at once? (covered, small, and no signal at all)
"""

import json
from datetime import date
from pathlib import Path

import claims

POLICIES = json.loads((Path(__file__).parent / "data" / "policies.json").read_text())["policies"]

FAST_TRACK_EUR = 1000  # a covered claim up to this estimate, with no signal, is paid without a person
NEW_POLICY_DAYS = 30  # a loss this soon after the start is a classic fraud signal
MANY_CLAIMS = 2  # this many earlier claims in 3 years


def _loss_day(facts: dict) -> date | None:
    try:
        return date.fromisoformat(facts["loss_date"])
    except (KeyError, ValueError):
        return None


def check_policy(policy_id: str, facts: dict) -> dict:
    policy = POLICIES.get(policy_id.upper())
    if policy is None:
        return {"covered": False, "reason": f"There is no policy {policy_id}."}
    result = {"holder": policy["holder"], "vehicle": policy["vehicle"], "product": policy["product"],
              "deductible_eur": policy["deductible_eur"], "sum_insured_eur": policy["sum_insured_eur"]}
    day = _loss_day(facts)
    start, end = date.fromisoformat(policy["start"]), date.fromisoformat(policy["end"])
    if day is None:
        return result | {"covered": False, "reason": "The date of the loss is not clear."}
    if not start <= day <= end:
        return result | {"covered": False, "reason": f"The policy was not active on {day} "
                                                     f"(it ran from {start} to {end})."}
    if facts["peril"] not in policy["covers"]:
        return result | {"covered": False, "reason": f"{policy['product']} does not cover {facts['peril']}."}
    payout = max(0.0, min(facts["estimated_eur"], policy["sum_insured_eur"]) - policy["deductible_eur"])
    return result | {"covered": True, "reason": f"{policy['product']} covers {facts['peril']}.",
                     "payout_eur": round(payout, 2)}


def check_history(claim_id: str, policy_id: str, facts: dict) -> dict:
    policy = POLICIES.get(policy_id.upper())
    day = _loss_day(facts)
    if policy is None or day is None:
        return {"flags": []}
    flags = []
    days_in = (day - date.fromisoformat(policy["start"])).days
    if 0 <= days_in < NEW_POLICY_DAYS:
        flags.append(f"The loss came {days_in} days after the policy started.")
    recent = [c for c in policy["prior_claims"] if (day - date.fromisoformat(c)).days <= 3 * 365]
    if len(recent) >= MANY_CLAIMS:
        flags.append(f"{len(recent)} earlier claims in the last 3 years.")
    duplicates = claims.same_loss(policy_id, facts["loss_date"], exclude=claim_id)
    if duplicates:
        flags.append(f"Same policy and same day as {', '.join(duplicates)}.")
    if facts["peril"] == "theft" and not facts.get("police_report"):
        flags.append("A theft without a police report.")
    return {"flags": flags}


def triage(policy: dict, history: dict, damage: dict, facts: dict) -> dict:
    """Route the claim: pay it now, or give it to an adjuster with a recommendation."""
    signals = list(history["flags"])
    if not damage["consistent"]:
        signals.append("The damage does not fit the story.")
    if not policy["covered"]:
        # even a clear NO goes to a person: an automatic rejection is a decision about a human
        return {"route": "adjuster", "signals": signals,
                "recommendation": {"action": "reject", "payout_eur": 0, "reason": policy["reason"]}}
    recommendation = {"action": "approve", "payout_eur": policy["payout_eur"], "reason": policy["reason"]}
    if signals or facts["estimated_eur"] > FAST_TRACK_EUR:
        return {"route": "adjuster", "signals": signals, "recommendation": recommendation}
    return {"route": "fast_track", "signals": [], "recommendation": recommendation}


def check_payout(policy_id: str, payout_eur: float) -> str | None:
    """An adjuster may change the amount - but never above what the policy can pay."""
    policy = POLICIES[policy_id.upper()]
    limit = policy["sum_insured_eur"] - policy["deductible_eur"]
    if not 0 <= payout_eur <= limit:
        return f"The payout must be between 0 and {limit} EUR for {policy_id}."
    return None
