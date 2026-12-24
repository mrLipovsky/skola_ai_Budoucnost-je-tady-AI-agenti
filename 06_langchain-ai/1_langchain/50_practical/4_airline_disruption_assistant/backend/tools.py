"""Tools of the disruption assistant - the airline's booking system.

rebook_passenger changes a ticket, so agent.py asks the PASSENGER for
consent first. file_compensation_claim moves money, so it checks the
amount against eu261.py and refuses a wrong one.

Flights and airports are read-only reference data (data/airline.json).
Bookings change, so they live in a database (bookings.py).
"""

import json
from datetime import datetime
from pathlib import Path

from langchain.tools import tool

import bookings
import eu261

AIRLINE = json.loads((Path(__file__).parent / "data" / "airline.json").read_text())
FLIGHTS = AIRLINE["flights"]


def _t(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M")


def _options(cancelled_key: str) -> list[dict]:
    original = FLIGHTS[cancelled_key]
    options = []
    for i, legs in enumerate(AIRLINE["reroute_options"].get(cancelled_key, []), start=1):
        first, last = FLIGHTS[legs[0]], FLIGHTS[legs[-1]]
        late_h = (_t(last["arrival"]) - _t(original["arrival"])).total_seconds() / 3600
        options.append({
            "option_id": f"OPT-{i}",
            "flights": [leg.split("|")[0] for leg in legs],
            "via": [FLIGHTS[leg]["to"] for leg in legs[:-1]],
            "departure": first["departure"],
            "arrival": last["arrival"],
            "arrives_hours_later_than_planned": round(late_h, 1),
            "seats_left": min(FLIGHTS[leg]["seats_left"] for leg in legs),
            "_legs": legs,
        })
    return options


def _cancelled_segment(booking: dict) -> str | None:
    return next((s for s in booking["segments"] if FLIGHTS[s]["status"] == "cancelled"), None)


@tool
def get_booking(booking_ref: str) -> dict:
    """Get a booking by its 6-letter reference: passenger, fare and flights."""
    booking = bookings.get(booking_ref)
    if booking is None:
        return {"error": f"No booking {booking_ref}"}
    flights = [{"flight": s.split("|")[0], **FLIGHTS[s]} for s in booking["segments"]]
    return {"booking_ref": booking_ref.upper(), **booking, "segments": flights}


@tool
def find_rebooking_options(booking_ref: str) -> list[dict]:
    """Find new flights for the cancelled flight of a booking, earliest first."""
    booking = bookings.get(booking_ref)
    if booking is None:
        return [{"error": f"No booking {booking_ref}"}]
    key = _cancelled_segment(booking)
    if key is None:
        return [{"info": "No cancelled flight in this booking."}]
    return [{k: v for k, v in o.items() if k != "_legs"} for o in _options(key)]


@tool
def check_compensation(booking_ref: str, option_id: str | None = None) -> dict:
    """Calculate EU261 compensation and care (meals, hotel) for a cancelled flight.

    Args:
        booking_ref: The booking reference.
        option_id: The rebooking option the passenger takes, if any (for example 'OPT-1').
    """
    booking = bookings.get(booking_ref)
    if booking is None:
        return {"error": f"No booking {booking_ref}"}
    key = booking.get("cancelled") or _cancelled_segment(booking)
    if key is None:
        return {"info": "No cancelled flight in this booking."}
    f = FLIGHTS[key]
    option_id = option_id or booking.get("rebooked_option")
    option = next((o for o in _options(key) if o["option_id"] == option_id), None)
    airports = AIRLINE["airports"]
    return eu261.compensation(
        km=eu261.distance_km(airports[f["from"]], airports[f["to"]]),
        intra_eu=True,  # PRG, FRA and LIS are all in the EU
        extraordinary=f["extraordinary"],
        informed=_t(f["passengers_informed"]),
        departure=_t(f["departure"]),
        arrival=_t(f["arrival"]),
        new_departure=_t(option["departure"]) if option else None,
        new_arrival=_t(option["arrival"]) if option else None,
    )


@tool
def rebook_passenger(booking_ref: str, option_id: str) -> dict:
    """Move the passenger to a new flight option. Needs the passenger's consent."""
    booking = bookings.get(booking_ref)
    if booking is None:
        return {"rebooked": False, "error": f"No booking {booking_ref}"}
    key = booking.get("cancelled") or _cancelled_segment(booking)
    option = next((o for o in _options(key) if o["option_id"] == option_id), None)
    if option is None:
        return {"rebooked": False, "error": f"No option {option_id}"}
    booking["cancelled"] = key
    booking["segments"] = option["_legs"]
    booking["rebooked_option"] = option_id
    bookings.save(booking_ref, booking)
    return {"rebooked": True, "booking_ref": booking_ref.upper(), "new_flights": option["flights"],
            "departure": option["departure"], "arrival": option["arrival"],
            "boarding_passes": "sent by e-mail"}


@tool
def file_compensation_claim(booking_ref: str, amount_eur: int) -> dict:
    """File the EU261 compensation claim. The amount must come from check_compensation."""
    booking = bookings.get(booking_ref)
    if booking is None:
        return {"filed": False, "error": f"No booking {booking_ref}"}
    if "claim" in booking:  # one claim per booking - a second call never pays twice
        return {"filed": True, "already_filed": True, **booking["claim"]}
    expected = check_compensation.invoke({"booking_ref": booking_ref})["compensation_eur"]
    if amount_eur != expected:
        # code decides: a wrong amount from the model never reaches finance
        return {"filed": False, "error": f"Amount {amount_eur} EUR is wrong. EU261 says {expected} EUR."}
    booking["claim"] = {"claim_id": f"CLM-{booking_ref.upper()}", "amount_eur": amount_eur,
                        "paid_to": "the card used for the booking, in 7 days"}
    bookings.save(booking_ref, booking)
    return {"filed": True, **booking["claim"]}


TOOLS = [
    get_booking,
    find_rebooking_options,
    check_compensation,
    rebook_passenger,
    file_compensation_claim,
]
