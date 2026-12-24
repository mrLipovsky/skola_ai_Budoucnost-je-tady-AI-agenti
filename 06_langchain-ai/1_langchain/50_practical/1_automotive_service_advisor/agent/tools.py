"""Tools of the service advisor.

Two tools call live, free US government APIs (NHTSA, no key needed).
The other three read the dealer's own data, which a real dealer keeps in
its DMS (dealer management system). Here it is JSON files in data/.
"""

import json
import zlib
from datetime import date, timedelta
from pathlib import Path

import httpx
from langchain.tools import tool

DATA = Path(__file__).parent / "data"
DTC_CODES = json.loads((DATA / "dtc_codes.json").read_text())
SERVICE_HISTORY = json.loads((DATA / "service_history.json").read_text())

# drop-off times of the workshop - the car stays for the day
DROP_OFF_TIMES = ["07:30", "09:00", "11:00"]
BOOKED: dict[str, dict] = {}  # slot_id -> appointment (the DMS, in memory)


def _decode(vin: str) -> dict:
    url = f"https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}"
    r = httpx.get(url, params={"format": "json"}, timeout=20).json()["Results"][0]
    return r


def _is_free(slot_id: str) -> bool:
    # a stable "busy" pattern, so every run sees the same calendar
    busy = zlib.crc32(slot_id.encode()) % 3 == 0
    return not busy and slot_id not in BOOKED


@tool
def decode_vin(vin: str) -> dict:
    """Decode a 17-character VIN into make, model, year, engine and drive.

    Args:
        vin: The vehicle identification number, for example '3VV2B7AX8KM123456'.
    """
    r = _decode(vin)
    if r["ErrorCode"] != "0":
        return {"vin": vin, "error": r["ErrorText"]}
    return {
        "vin": vin,
        "make": r["Make"].title(),
        "model": r["Model"],
        "model_year": r["ModelYear"],
        "trim": r["Trim"],
        "engine": f'{r["DisplacementL"]} L {r["FuelTypePrimary"].lower()}',
        "drive": r["DriveType"],
        "built_in": r["PlantCountry"].title(),
    }


@tool
def get_open_recalls(vin: str) -> dict:
    """List the safety recalls that are still open for this exact car.

    Gets every recall for the make, model and year from NHTSA, then removes
    the recalls that the dealer has already done on this VIN.

    Args:
        vin: The vehicle identification number.
    """
    r = _decode(vin)
    recalls = httpx.get(
        "https://api.nhtsa.gov/recalls/recallsByVehicle",
        params={"make": r["Make"], "model": r["Model"], "modelYear": r["ModelYear"]},
        timeout=20,
    ).json()["results"]

    done = set(SERVICE_HISTORY.get(vin, {}).get("completed_recalls", []))
    open_recalls = [
        {
            "campaign": x["NHTSACampaignNumber"],
            "component": x["Component"],
            "summary": x["Summary"][:300],
            "remedy": x["Remedy"][:200],
            "fixed_over_the_air": x.get("overTheAirUpdate", False),
        }
        for x in recalls
        if x["NHTSACampaignNumber"] not in done
    ]
    return {
        "vin": vin,
        "recalls_for_model": len(recalls),
        "already_done_on_this_car": sorted(done),
        "open": open_recalls,
        "note": "Recall work is free of charge for the customer.",
    }


@tool
def lookup_trouble_code(code: str) -> dict:
    """Explain an OBD-II diagnostic trouble code (DTC), for example 'P0420'.

    Returns what the code means, how serious it is, if the car is safe to
    drive, the usual repair and the price range in EUR.

    Args:
        code: The trouble code from the car's scanner.
    """
    code = code.strip().upper()
    info = DTC_CODES.get(code)
    if info is None:
        return {"code": code, "found": False, "advice": "Unknown code. Book a 1 hour diagnosis."}
    low, high = info["cost_eur"]
    return {"code": code, "found": True, **info, "cost_eur": f"{low}-{high} EUR"}


@tool
def find_service_slots(days_ahead: int = 7) -> list[dict]:
    """Find free drop-off slots in the workshop for the next working days.

    Args:
        days_ahead: How many calendar days ahead to look. Default is 7.
    """
    free = []
    day = date.today()
    for _ in range(days_ahead):
        day += timedelta(days=1)
        if day.weekday() >= 5:  # the workshop is closed on weekends
            continue
        for t in DROP_OFF_TIMES:
            slot_id = f"{day.isoformat()}T{t}"
            if _is_free(slot_id):
                free.append({"slot_id": slot_id, "when": f"{day:%a %d %b} {t}"})
    return free[:5]


@tool
def book_service_appointment(
    vin: str, slot_id: str, customer_name: str, work_items: list[str]
) -> dict:
    """Book the car into the workshop. Use a slot_id from find_service_slots.

    Args:
        vin: The vehicle identification number.
        slot_id: The slot to book, for example '2026-10-26T07:30'.
        customer_name: Full name of the customer.
        work_items: The jobs to do, for example ['Diagnose P0420', 'Recall 22V226000'].
    """
    if not _is_free(slot_id):
        return {"booked": False, "error": f"Slot {slot_id} is not free. Call find_service_slots."}
    appointment_id = f"RO-{zlib.crc32((vin + slot_id).encode()) % 100000:05d}"
    BOOKED[slot_id] = {"vin": vin, "customer": customer_name, "work": work_items}
    return {
        "booked": True,
        "appointment_id": appointment_id,
        "slot_id": slot_id,
        "work_items": work_items,
    }


TOOLS = [
    decode_vin,
    get_open_recalls,
    lookup_trouble_code,
    find_service_slots,
    book_service_appointment,
]
