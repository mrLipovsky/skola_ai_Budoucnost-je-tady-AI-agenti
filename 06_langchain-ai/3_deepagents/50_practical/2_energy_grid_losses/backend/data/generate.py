"""Make the grid data of Beskydy Grid (a fictional distribution system operator).

    python3 generate.py      # writes the 4 CSV files next to this script

The same seed gives the same files. Plain Python, no packages.

What is in the data - and what the analyst must find:
- 6 districts (D1-D6), 30 smart meters each, 3 transformers per district.
- feeders.csv: the energy that went INTO each district per day (the substation meter).
- meters.csv: what each customer meter REPORTED per day. Empty = no reading came in.
- Loss = energy in - energy reported. Normal: about 5-6 %, the "technical" losses
  of cables and transformers. They grow when it is cold, because the load grows.
- A cold week, 20-27 October, in every district: losses go up a little everywhere.
- PLANTED in district D4, October 2026:
  1. the data concentrator of transformer T4-2 fails on 24 October: its 10 meters
     send no readings until the end of the month (the energy still flows);
  2. the bakery meter M4-27 reports only 15 % of its real use from 14 October
     (a tampered meter).
"""

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
random.seed(2026)

DAYS = [date(2026, 1, 1) + timedelta(days=i) for i in range((date(2026, 10, 31) - date(2026, 1, 1)).days + 1)]
DISTRICTS = [f"D{n}" for n in range(1, 7)]
CONCENTRATOR_DOWN = date(2026, 10, 24)
TAMPERED_FROM = date(2026, 10, 14)


def temperature(day: date) -> float:
    """Brno-like: about -1 C in January, 21 C in July. A cold snap in late October."""
    t = 10 + 11 * math.sin(2 * math.pi * (day.timetuple().tm_yday - 110) / 365) + random.gauss(0, 2)
    if date(2026, 10, 20) <= day <= date(2026, 10, 27):
        t -= 9
    return round(t, 1)


meters = []
for district in DISTRICTS:
    for n in range(1, 31):
        meter_id = f"M{district[1]}-{n:02d}"
        transformer = f"T{district[1]}-{(n - 1) // 10 + 1}"
        kind, base = "household", random.uniform(7, 13)
        if n in (5, 15, 25):
            kind, base = "shop", random.uniform(22, 35)
        if meter_id == "M4-27":
            kind, base = "bakery", 48.0
        meters.append({"meter_id": meter_id, "district": district, "transformer": transformer,
                       "customer_type": kind, "base": base})

weather, feeders, readings = [], [], []
for day in DAYS:
    temp = temperature(day)
    weather.append({"date": day.isoformat(), "temp_c": temp})
    heating = 1 + 0.03 * max(0.0, 15 - temp)  # electric heating and heat pumps
    real_by_district = {d: 0.0 for d in DISTRICTS}
    for m in meters:
        real = m["base"] * heating * random.uniform(0.85, 1.15)
        real_by_district[m["district"]] += real
        reported: float | None = real
        if m["district"] == "D4":
            if m["meter_id"] == "M4-27" and day >= TAMPERED_FROM:
                reported = real * 0.15
            if m["transformer"] == "T4-2" and day >= CONCENTRATOR_DOWN:
                reported = None
        if reported is not None and random.random() < 0.002:  # a lost reading now and then, everywhere
            reported = None
        readings.append({"date": day.isoformat(), "meter_id": m["meter_id"],
                         "kwh": "" if reported is None else round(reported, 2)})
    for district in DISTRICTS:
        # technical losses: about 5 %, and more under a higher load (I^2 R)
        technical = 0.045 + 0.0012 * max(0.0, 15 - temp) + random.gauss(0, 0.002)
        feeders.append({"date": day.isoformat(), "district": district,
                        "energy_in_kwh": round(real_by_district[district] * (1 + technical), 1)})


def write(name: str, rows: list[dict], fields: list[str]) -> None:
    with open(HERE / name, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{name}: {len(rows)} rows")


write("meters_info.csv", meters, ["meter_id", "district", "transformer", "customer_type"])
write("meters.csv", readings, ["date", "meter_id", "kwh"])
write("feeders.csv", feeders, ["date", "district", "energy_in_kwh"])
write("weather.csv", weather, ["date", "temp_c"])
