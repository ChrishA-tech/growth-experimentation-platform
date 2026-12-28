"""Observational pre/post analysis on live GB carbon intensity readings.

Splits real half-hourly readings into two equal periods. This is not a randomised experiment, so differences are
descriptive and no causal claim is made. Intervals resample whole days, because readings within a day are alike.
The randomised check of the same methods is in placebo.py.

The forecast used here is the API's stored value. The API overwrites a forecast as it is revised, so this is the
last revision, not a day-ahead forecast.

Writes reports/experiment.json and outputs/results.json with provenance.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def day_bootstrap_diff(df: pd.DataFrame, column: str, B: int = 4000, seed: int = 1) -> np.ndarray:
    """95% interval for the post-minus-pre mean, resampling whole days within each period."""
    rng, parts = np.random.default_rng(seed), []
    for period in ("pre", "post"):
        g = df[df.period == period].groupby("day_index")[column]
        total, count = g.sum().to_numpy(float), g.size().to_numpy(float)
        picks = rng.integers(len(total), size=(B, len(total)))
        parts.append(total[picks].sum(1) / count[picks].sum(1))
    return np.percentile(parts[1] - parts[0], [2.5, 97.5])


def forecast_adjusted(y: np.ndarray, x: np.ndarray, group: np.ndarray) -> tuple[float, float, float]:
    """Raw difference, difference after allowing for the forecast, and the within-period variance explained.

    This uses the CUPED formula but is not CUPED: the forecast itself differs between the periods, so the result
    describes how much of the change the forecast already showed. The slope is fitted within periods, so the change
    between them cannot inflate it.
    """
    pre, post = group == "pre", group == "post"
    if pre.sum() == 0 or post.sum() == 0:
        raise ValueError("needs both pre and post observations")
    xc, yc = x.astype(float).copy(), y.astype(float).copy()
    for g in (pre, post):
        xc[g] -= xc[g].mean()
        yc[g] -= yc[g].mean()
    if (xc**2).sum() == 0:
        raise ValueError("the forecast has zero variance")
    slope = (xc * yc).sum() / (xc**2).sum()
    raw = y[post].mean() - y[pre].mean()
    adjusted = raw - slope * (x[post].mean() - x[pre].mean())
    return float(raw), float(adjusted), float(1 - ((yc - slope * xc) ** 2).sum() / (yc**2).sum())


def analyse(df: pd.DataFrame) -> dict:
    pre, post = df[df.period == "pre"], df[df.period == "post"]
    if len(pre) < 100 or len(post) < 100:
        raise ValueError("need at least 100 observations per period")
    diff = float(post.low_carbon.mean() - pre.low_carbon.mean())
    ci = day_bootstrap_diff(df, "low_carbon")
    mean_ci = day_bootstrap_diff(df, "actual_gco2_kwh")
    naive, adj, var_cut = forecast_adjusted(df.actual_gco2_kwh.values, df.forecast_gco2_kwh.values, df.period.values)
    # Baseline beside every headline: forecast-only low-carbon share and the
    # pre-period mean intensity are the naive comparators.
    return {
        "design": "observational pre/post, no randomisation, no causal claim",
        "n_pre": int(len(pre)), "n_post": int(len(post)),
        "primary_metric": "share of half hours with actual intensity <= 100 gCO2/kWh",
        "pre_low_carbon_share": round(float(pre.low_carbon.mean()), 4),
        "post_low_carbon_share": round(float(post.low_carbon.mean()), 4),
        "difference_pp": round(diff * 100, 2),
        "day_bootstrap_ci_pp": [round(float(ci[0]) * 100, 2), round(float(ci[1]) * 100, 2)],
        "baseline_forecast_low_share_pre": round(float(pre.forecast_low.mean()), 4),
        "baseline_forecast_low_share_post": round(float(post.forecast_low.mean()), 4),
        "mean_actual_pre_gco2_kwh": round(float(pre.actual_gco2_kwh.mean()), 2),
        "mean_actual_post_gco2_kwh": round(float(post.actual_gco2_kwh.mean()), 2),
        "mean_difference_day_bootstrap_ci": [round(float(v), 2) for v in mean_ci],
        "intensity_diff_naive_gco2_kwh": round(naive, 2),
        "intensity_diff_forecast_adjusted_gco2_kwh": round(adj, 2),
        "forecast_kind": "stored forecast, last revision; not a day-ahead forecast",
        "variance_explained_by_forecast_within_periods_pct": round(var_cut * 100, 1),
        "error_analysis": {
            "forecast_mae_gco2_kwh": round(float((df.actual_gco2_kwh - df.forecast_gco2_kwh).abs().mean()), 2),
            "forecast_bias_gco2_kwh": round(float((df.actual_gco2_kwh - df.forecast_gco2_kwh).mean()), 2),
            "note": "the stored forecast is revised close to delivery, so this error is smaller than a day-ahead error",
        },
    }


def main() -> None:
    df = pd.read_parquet(ROOT / "data" / "observations.parquet")
    result = analyse(df)
    provenance = json.loads((ROOT / "outputs" / "provenance.json").read_text(encoding="utf-8"))
    payload = {"provenance": provenance, "results": result}
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "reports" / "experiment.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (ROOT / "outputs" / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
