"""Building blocks for the analyst, baked into the sandbox image (read-only, on PYTHONPATH).

The model still writes and runs its own scripts. But the parts that a small model gets
wrong - the join of meters to districts, the baseline, "normal" use, kWh per cause - are
here once, tested, with the same definitions that code checks with (agent/checks.py).

    import gridlib as g
    print(g.monthly_loss("D4"))
    print(g.missing_readings("D4", "2026-10").head(15))

Every function returns a pandas DataFrame (or a number). It finds nothing by itself:
which rows matter, and why, is the analyst's work.
"""

from functools import cache

import pandas as pd

DATA = "/workspace/data"

# the model reads printed tables: all columns, no "..." in the middle
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)


@cache
def _load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    feeders = pd.read_csv(f"{DATA}/feeders.csv", parse_dates=["date"])
    info = pd.read_csv(f"{DATA}/meters_info.csv")
    meters = pd.read_csv(f"{DATA}/meters.csv", parse_dates=["date"]).merge(info, on="meter_id")
    for df in (feeders, meters):
        df["month"] = df["date"].dt.strftime("%Y-%m")
    return feeders, meters, info


def meters(district: str) -> pd.DataFrame:
    """One row per meter and day of one district: date, month, meter_id, kwh (empty = no
    reading arrived), transformer, customer_type."""
    return _load()[1].query("district == @district").copy()


def weather() -> pd.DataFrame:
    """date, temp_c - the daily mean temperature."""
    return pd.read_csv(f"{DATA}/weather.csv", parse_dates=["date"])


def monthly_loss(district: str) -> pd.DataFrame:
    """One row per month: energy_in_kwh, reported_kwh, loss_kwh, loss_pct, missing_readings."""
    feeders, all_meters, _ = _load()
    energy_in = feeders.query("district == @district").groupby("month")["energy_in_kwh"].sum()
    m = all_meters.query("district == @district")
    table = pd.DataFrame({
        "energy_in_kwh": energy_in,
        "reported_kwh": m.groupby("month")["kwh"].sum(),
        "missing_readings": m["kwh"].isna().groupby(m["month"]).sum(),
    })
    table["loss_kwh"] = table["energy_in_kwh"] - table["reported_kwh"]
    table["loss_pct"] = 100 * table["loss_kwh"] / table["energy_in_kwh"]
    return table.round(2)


def baseline_pct(district: str, month: str) -> float:
    """The mean of the monthly loss % from January to the month before `month` (same year)."""
    table = monthly_loss(district)
    before = table[(table.index >= f"{month[:4]}-01") & (table.index < month)]
    return round(float(before["loss_pct"].mean()), 2)


def extra_loss_kwh(district: str, month: str) -> float:
    """The loss of `month` ABOVE the baseline, in kWh - what the causes must explain."""
    row = monthly_loss(district).loc[month]
    return round(float(row["energy_in_kwh"] * (row["loss_pct"] - baseline_pct(district, month)) / 100), 1)


def _normal(district: str, month: str) -> pd.Series:
    """Each meter's mean daily use in the months before `month`."""
    m = meters(district)
    return m[m["month"] < month].groupby("meter_id")["kwh"].mean()


def missing_readings(district: str, month: str) -> pd.DataFrame:
    """One row per meter with days without a reading in `month`: transformer, missing_days,
    first_missing_day, normal_daily_kwh, kwh_not_counted (= missing_days x normal_daily_kwh).
    Most missing days first."""
    m = meters(district).query("month == @month")
    gaps = m[m["kwh"].isna()]
    table = gaps.groupby("meter_id").agg(transformer=("transformer", "first"), missing_days=("date", "size"),
                                         first_missing_day=("date", "min"))
    table["normal_daily_kwh"] = _normal(district, month).reindex(table.index)
    table["kwh_not_counted"] = table["missing_days"] * table["normal_daily_kwh"]
    table["first_missing_day"] = table["first_missing_day"].dt.strftime("%Y-%m-%d")
    return table.sort_values("missing_days", ascending=False).round(1)


def usage_change(district: str, month: str) -> pd.DataFrame:
    """One row per meter: its use in `month` against its own months before, on the days
    that DID report. transformer, customer_type, normal_daily_kwh, month_daily_kwh,
    change_pct, kwh_less (how much less than normal it reported), first_low_day (the first
    day under half of normal). The biggest drop first."""
    m = meters(district)
    now = m[(m["month"] == month) & m["kwh"].notna()]
    normal = _normal(district, month)
    table = now.groupby("meter_id").agg(transformer=("transformer", "first"), customer_type=("customer_type", "first"),
                                        days=("kwh", "size"), month_daily_kwh=("kwh", "mean"), month_kwh=("kwh", "sum"))
    table["normal_daily_kwh"] = normal.reindex(table.index)
    table["change_pct"] = 100 * (table["month_daily_kwh"] / table["normal_daily_kwh"] - 1)
    table["kwh_less"] = (table["normal_daily_kwh"] * table["days"] - table["month_kwh"]).clip(lower=0)
    low = now[now["kwh"] < 0.5 * now["meter_id"].map(normal)]
    table["first_low_day"] = low.groupby("meter_id")["date"].min().dt.strftime("%Y-%m-%d").reindex(table.index)
    cols = ["transformer", "customer_type", "normal_daily_kwh", "month_daily_kwh", "change_pct", "kwh_less", "first_low_day"]
    return table[cols].sort_values("change_pct").round(1)


def by_transformer(district: str, month: str) -> pd.DataFrame:
    """One row per transformer: meters, missing_readings, reported_kwh in `month`, and the
    change against its normal (the months before, per day)."""
    m = meters(district)
    def per_day(df: pd.DataFrame) -> pd.Series:
        return df.groupby("transformer")["kwh"].sum() / df["date"].nunique()
    now = m[m["month"] == month]
    table = pd.DataFrame({
        "meters": now.groupby("transformer")["meter_id"].nunique(),
        "missing_readings": now["kwh"].isna().groupby(now["transformer"]).sum(),
        "reported_kwh": now.groupby("transformer")["kwh"].sum(),
        "change_pct": 100 * (per_day(now) / per_day(m[m["month"] < month]) - 1),
    })
    return table.round(1)
