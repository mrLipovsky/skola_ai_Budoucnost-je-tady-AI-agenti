"""What code checks after the agent: are its numbers, its meters and its kWh real?

The agent's numbers come from code that the MODEL wrote. That code can be
wrong in quiet ways (a wrong join, a missing reading counted as zero). So
this file computes the same numbers again, from the same CSV files, with
code that WE wrote - and marks every claim that does not hold.
"""

import csv
import io
from collections import defaultdict

TOLERANCE_PP = 0.3  # percentage points


def _rows(files: dict[str, bytes], name: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(files[name].decode())))


def loss_table(files: dict[str, bytes]) -> dict[tuple[str, str], float]:
    """{("D4", "2026-10"): 18.9, ...} - loss % per district and month."""
    district_of = {r["meter_id"]: r["district"] for r in _rows(files, "meters_info.csv")}
    energy_in, reported = defaultdict(float), defaultdict(float)
    for r in _rows(files, "feeders.csv"):
        energy_in[(r["district"], r["date"][:7])] += float(r["energy_in_kwh"])
    for r in _rows(files, "meters.csv"):
        if r["kwh"]:
            reported[(district_of[r["meter_id"]], r["date"][:7])] += float(r["kwh"])
    return {key: round(100 * (energy_in[key] - reported[key]) / energy_in[key], 2) for key in energy_in}


def _meter_months(files: dict[str, bytes]) -> tuple[dict, dict]:
    """per meter: {month: [kwh, ...]} and {month: number of missing days}"""
    use, missing = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(int))
    for r in _rows(files, "meters.csv"):
        if r["kwh"]:
            use[r["meter_id"]][r["date"][:7]].append(float(r["kwh"]))
        else:
            missing[r["meter_id"]][r["date"][:7]] += 1
    return use, missing


def _baseline(losses: dict, district: str, month: str) -> float | None:
    """The average monthly loss of January to September (the definition in the prompt)."""
    before = [v for (d, m), v in losses.items() if d == district and m.startswith(month[:4]) and m < f"{month[:4]}-10"]
    return round(sum(before) / len(before), 2) if before else None


def check(analysis: dict, files: dict[str, bytes]) -> dict:
    """Every number and every meter of the Analysis, computed again by code.

    `problems` lists what does not hold, in words the agent can act on - main.py
    sends them back once.
    """
    losses = loss_table(files)
    district, month = analysis["district"], analysis["month"]
    true_loss, true_baseline = losses.get((district, month)), _baseline(losses, district, month)
    use, missing = _meter_months(files)
    under = defaultdict(list)
    for r in _rows(files, "meters_info.csv"):
        under[r["transformer"]].append(r["meter_id"])
    problems = []

    def normal(meter: str) -> float:
        """the meter's mean daily use in the months before"""
        days = [x for m, v in use[meter].items() if m < month for x in v]
        return sum(days) / len(days) if days else 0.0

    causes = []
    for cause in analysis["causes"]:
        # a transformer id in the meter list (the model does that) means all meters under it
        named = [m for ids in cause["meters"] for m in under.get(ids, [ids])]
        meters = named or (under.get(cause.get("transformer") or "", []) if cause["kind"] == "missing_readings" else [])
        verdicts, kwh = {}, None
        for meter in meters:
            if meter not in use and meter not in missing:
                verdicts[meter] = "no such meter"
            elif cause["kind"] == "missing_readings":
                days = missing[meter].get(month, 0)
                verdicts[meter] = f"ok: {days} days without a reading" if days >= 3 else f"wrong: only {days} days missing"
                kwh = (kwh or 0) + days * normal(meter)  # what the meter would have reported
            elif cause["kind"] == "suspected_tampering":
                now = use[meter].get(month, [])
                drop = 1 - (sum(now) / len(now)) / normal(meter) if now and normal(meter) else 0
                verdicts[meter] = f"ok: {drop:.0%} less than before" if drop >= 0.3 else f"wrong: only {drop:.0%} less"
                kwh = (kwh or 0) + max(0.0, normal(meter) * len(now) - sum(now))  # what it did not report
        if cause["kind"] in ("missing_readings", "suspected_tampering") and not meters:
            problems.append(f"{cause['kind']}: name the meters (or the transformer), so code can check them")
        for meter, verdict in verdicts.items():
            if not verdict.startswith("ok"):
                problems.append(f"{cause['kind']} {meter}: {verdict}")
        agent_kwh = cause.get("kwh")
        if kwh is not None and agent_kwh and abs(agent_kwh - kwh) > 0.3 * kwh:
            problems.append(f"{cause['kind']}: you say {agent_kwh:.0f} kWh, the data says about {kwh:.0f} kWh")
        causes.append({**cause, "verdicts": verdicts, "kwh_code": round(kwh) if kwh is not None else None})

    def near(agent: float, truth: float | None, name: str) -> bool:
        ok = truth is not None and abs(agent - truth) <= TOLERANCE_PP
        if not ok:
            problems.append(f"{name} is {agent}, code computes {truth}")
        return ok

    result = {
        "loss_pct": {"agent": analysis["loss_pct"], "code": true_loss, "ok": near(analysis["loss_pct"], true_loss, "loss_pct")},
        "baseline_loss_pct": {"agent": analysis["baseline_loss_pct"], "code": true_baseline,
                              "ok": near(analysis["baseline_loss_pct"], true_baseline, "baseline_loss_pct (the Jan-Sep average)")},
        "causes": causes,
    }

    # do the causes add up? Code's kWh where code can compute it, the agent's for the rest
    energy_in = sum(float(r["energy_in_kwh"]) for r in _rows(files, "feeders.csv")
                    if r["district"] == district and r["date"].startswith(month))
    extra = energy_in * ((true_loss or 0) - (true_baseline or 0)) / 100
    explained = sum(c["kwh_code"] if c["kwh_code"] is not None else (c.get("kwh") or 0) for c in causes)
    share = round(explained / extra, 2) if extra > 0 else 1.0
    result["balance"] = {"extra_kwh": round(extra), "explained_kwh": round(explained), "share": share}
    if share < 0.75:
        problems.append(f"your causes explain {explained:.0f} kWh (counted by code), but the extra loss above the "
                        f"baseline is {extra:.0f} kWh - {share:.0%}. Something is still missing.")
    elif share > 1.25:
        problems.append(f"your causes explain {explained:.0f} kWh, more than the extra loss above the baseline "
                        f"({extra:.0f} kWh) - {share:.0%}. Count only what is ABOVE the baseline, and nothing twice.")
    result["problems"] = problems
    return result


def score(analysis: dict, expected: dict) -> tuple[int, int, list[str]]:
    """Terminal only: did the agent find the planted causes (expected.json)?"""
    expected = {k: v for k, v in expected.items() if not k.startswith("_")}
    found, missed = 0, []
    for name, want in expected.items():
        hit = any(c["kind"] == want["kind"] and (
            set(want.get("meters", [])) <= set(c["meters"])
            or (want.get("transformer") and want["transformer"] in (c.get("transformer"), *c["meters"]))
        ) for c in analysis["causes"])
        found += hit
        if not hit:
            missed.append(name)
    return found, len(expected), missed
