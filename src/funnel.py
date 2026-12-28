"""Threshold funnel on live observations: slots -> forecast low -> actual low
-> very low, overall and by observational period. Writes reports/funnel.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def funnel(df: pd.DataFrame) -> tuple[dict, dict]:
    n = len(df)
    if n == 0:
        raise ValueError("funnel needs at least one observation")
    stages = {
        "half_hours": int(n),
        "forecast_low": int(df.forecast_low.sum()),
        "actual_low": int(df.low_carbon.sum()),
        "actual_very_low": int(df.very_low_carbon.sum()),
    }
    rates = {
        "forecast_low_rate": round(stages["forecast_low"] / n, 4),
        "actual_low_rate": round(stages["actual_low"] / n, 4),
        "very_low_rate_of_low": round(stages["actual_very_low"] / max(stages["actual_low"], 1), 4),
        "very_low_rate_overall": round(stages["actual_very_low"] / n, 4),
    }
    return stages, rates


def main() -> None:
    df = pd.read_parquet(ROOT / "data" / "observations.parquet")
    stages, rates = funnel(df)
    by_period = {}
    for period, group in df.groupby("period"):
        s, r = funnel(group)
        by_period[period] = {"stages": s, "rates": r}
    weekly = (df.assign(week=(df.day_index // 7).astype(int))
              .groupby("week")
              .agg(half_hours=("obs_id", "size"),
                   low_carbon_rate=("low_carbon", "mean"),
                   mean_actual_gco2_kwh=("actual_gco2_kwh", "mean"))
              .round(4).reset_index().to_dict("records"))
    out = {"overall_stages": stages, "overall_rates": rates,
           "by_period": by_period, "weekly": weekly}
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "funnel.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"overall_rates": rates,
                      "actual_low_rate_by_period": {k: v["rates"]["actual_low_rate"]
                                                    for k, v in by_period.items()}}, indent=2))


if __name__ == "__main__":
    main()
