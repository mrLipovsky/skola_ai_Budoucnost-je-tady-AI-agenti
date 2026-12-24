"""EU Regulation 261/2004 - flight compensation rules, as plain code.

Money and law are never left to the model. The model collects the facts
and calls a tool. This file decides. Simplified, but the numbers are real:

- Art. 7(1): 250 EUR up to 1500 km, 400 EUR for intra-EU flights over
  1500 km and other flights of 1500-3500 km, 600 EUR above that.
- Art. 5(3): nothing for extraordinary circumstances (weather, ATC strike),
  but crew shortage or a technical fault is the airline's own problem.
- Art. 5(1)(c): nothing if passengers were told 14+ days before, or if the
  new flight leaves at most 1 h earlier and lands less than 2 h late.
- Art. 7(2): half if the new flight arrives at most 2/3/4 hours late.
- Art. 9: meals while waiting 2/3/4+ hours, a hotel if it goes overnight.
"""

from datetime import datetime
from math import asin, cos, radians, sin, sqrt


def distance_km(a: dict, b: dict) -> int:
    """Great-circle distance between two airports (the rule uses this)."""
    lat1, lon1, lat2, lon2 = map(radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return round(2 * 6371 * asin(sqrt(h)))


def compensation(
    km: int,
    intra_eu: bool,
    extraordinary: bool,
    informed: datetime,
    departure: datetime,
    arrival: datetime,
    new_departure: datetime | None = None,
    new_arrival: datetime | None = None,
) -> dict:
    if km <= 1500:
        amount, band, half_after_h, care_after_h = 250, "up to 1500 km", 2, 2
    elif intra_eu or km <= 3500:
        amount, band, half_after_h, care_after_h = 400, "intra-EU over 1500 km" if intra_eu else "1500-3500 km", 3, 3
    else:
        amount, band, half_after_h, care_after_h = 600, "over 3500 km", 4, 4

    days_notice = (departure - informed).days
    late_h = round((new_arrival - arrival).total_seconds() / 3600, 1) if new_arrival else None
    wait_h = round((new_departure - departure).total_seconds() / 3600, 1) if new_departure else None

    if extraordinary:
        amount, rule = 0, "Art. 5(3): extraordinary circumstances"
    elif days_notice >= 14:
        amount, rule = 0, "Art. 5(1)(c): told 14 or more days before"
    elif late_h is not None and late_h < 2 and wait_h >= -1:
        amount, rule = 0, "Art. 5(1)(c)(iii): new flight lands less than 2 h late"
    elif late_h is not None and late_h <= half_after_h:
        amount, rule = amount // 2, f"Art. 7(2): new flight arrives within {half_after_h} h, so 50%"
    else:
        rule = f"Art. 7(1): {band}"

    return {
        "distance_km": km,
        "compensation_eur": amount,
        "rule": rule,
        "arrival_delay_hours": late_h,
        "meal_voucher": bool(wait_h and wait_h >= care_after_h),
        "hotel_night": bool(new_departure and new_departure.date() > departure.date()),
        "paid_in": "money - a voucher only if the passenger agrees in writing (Art. 7(3))",
    }
