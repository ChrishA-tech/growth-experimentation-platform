"""Observational pre/post analysis on LIVE UK carbon intensity observations.

The experimentation toolkit (power/MDE, two-proportion test, bootstrap CI,
CUPED variance reduction, sequential confidence sequence) is applied to real
half-hourly observations split into equal pre and post periods. This is NOT a
randomised experiment: period differences are descriptive associations and no
causal claim is made. CUPED uses the day-ahead forecast intensity, fixed
before each half hour settles, as the pre-determined covariate.

Writes reports/experiment.json and outputs/results.json with provenance.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
Z = stats.norm.ppf


def power_mde(p: float, n_per_arm: int, alpha: float = 0.05, power: float = 0.80) -> float:
    """Minimum detectable absolute difference on a proportion, two-sided."""
    if not 0 < p < 1 or n_per_arm <= 0:
        raise ValueError("power_mde needs 0 < p < 1 and n_per_arm > 0")
    se = np.sqrt(2 * p * (1 - p) / n_per_arm)
    return float((Z(1 - alpha / 2) + Z(power)) * se)


def two_prop(c_succ: float, c_n: int, t_succ: float, t_n: int) -> tuple[float, float, float]:
    if c_n <= 0 or t_n <= 0:
        raise ValueError("two_prop needs positive group sizes")
    pc, pt = c_succ / c_n, t_succ / t_n
    p = (c_succ + t_succ) / (c_n + t_n)
    se = np.sqrt(p * (1 - p) * (1 / c_n + 1 / t_n))
    if se == 0:
        raise ValueError("two_prop undefined when pooled proportion is 0 or 1")
    z = (pt - pc) / se
    return float(pt - pc), float(2 * (1 - stats.norm.cdf(abs(z)))), float(z)


def bootstrap_diff(c: np.ndarray, t: np.ndarray, B: int = 4000, seed: int = 1) -> np.ndarray:
    """Percentile bootstrap CI resampling the real observations (seed fixed)."""
    rng = np.random.default_rng(seed)
    diffs = np.empty(B)
    for b in range(B):
        diffs[b] = rng.choice(t, t.size).mean() - rng.choice(c, c.size).mean()
    return np.percentile(diffs, [2.5, 97.5])


def cuped(y: np.ndarray, x: np.ndarray, group: np.ndarray) -> tuple[float, float, float]:
    """Naive and CUPED-adjusted post-minus-pre difference and variance cut."""
    if np.var(x) == 0:
        raise ValueError("CUPED covariate has zero variance")
    theta = np.cov(x, y)[0, 1] / np.var(x)
    y_adj = y - theta * (x - x.mean())
    pre, post = group == "pre", group == "post"
    if pre.sum() == 0 or post.sum() == 0:
        raise ValueError("CUPED needs both pre and post observations")
    naive = y[post].mean() - y[pre].mean()
    adj = y_adj[post].mean() - y_adj[pre].mean()
    var_cut = 1 - np.var(y_adj) / np.var(y)
    return float(naive), float(adj), float(var_cut)


def sequential_first_exclusion(df: pd.DataFrame) -> dict:
    """Always-valid confidence sequence for post low-carbon share minus pre share.

    Walks the post period in time order; reports the first day the sequence
    excludes zero, or that it never did. Descriptive monitoring only.
    """
    pre = df[df.period == "pre"].low_carbon.values.astype(float)
    post = df[df.period == "post"].sort_values("slot_start")
    base = pre.mean()
    var = 0.25  # sub-Gaussian variance proxy for a Bernoulli outcome
    for day, chunk in post.groupby("day_index"):
        cur = post[post.day_index <= day].low_carbon.values.astype(float)
        if len(cur) < 96:
            continue
        diff = cur.mean() - base
        n = len(cur)
        rad = np.sqrt(2 * var * np.log(np.sqrt(n + 1) / 0.05) / n)
        if abs(diff) - rad > 0:
            return {"excluded_zero": True, "day_index": int(day),
                    "post_observations_at_exclusion": int(n),
                    "diff_pp_at_exclusion": round(float(diff) * 100, 2)}
    return {"excluded_zero": False, "day_index": None,
            "post_observations_at_exclusion": int(len(post)),
            "diff_pp_at_exclusion": None}


def analyse(df: pd.DataFrame) -> dict:
    pre, post = df[df.period == "pre"], df[df.period == "post"]
    if len(pre) < 100 or len(post) < 100:
        raise ValueError("need at least 100 observations per period")
    n_arm = min(len(pre), len(post))
    mde = power_mde(float(df.low_carbon.mean()), n_arm)
    diff, pval, z = two_prop(pre.low_carbon.sum(), len(pre),
                             post.low_carbon.sum(), len(post))
    ci = bootstrap_diff(pre.low_carbon.values.astype(float),
                        post.low_carbon.values.astype(float))
    naive, adj, var_cut = cuped(df.actual_gco2_kwh.values,
                                df.forecast_gco2_kwh.values, df.period.values)
    # Baseline beside every headline: forecast-only low-carbon share and the
    # pre-period mean intensity are the naive comparators.
    return {
        "design": "observational pre/post, no randomisation, no causal claim",
        "n_pre": int(len(pre)), "n_post": int(len(post)),
        "primary_metric": "share of half hours with actual intensity <= 100 gCO2/kWh",
        "pre_low_carbon_share": round(float(pre.low_carbon.mean()), 4),
        "post_low_carbon_share": round(float(post.low_carbon.mean()), 4),
        "difference_pp": round(diff * 100, 2),
        "z_score": round(z, 2),
        "p_value": "<1e-50" if pval < 1e-50 else float(f"{pval:.3e}"),
        "bootstrap_ci_pp": [round(float(ci[0]) * 100, 2), round(float(ci[1]) * 100, 2)],
        "mde_pp_at_80pct_power": round(mde * 100, 2),
        "baseline_forecast_low_share_pre": round(float(pre.forecast_low.mean()), 4),
        "baseline_forecast_low_share_post": round(float(post.forecast_low.mean()), 4),
        "mean_actual_pre_gco2_kwh": round(float(pre.actual_gco2_kwh.mean()), 2),
        "mean_actual_post_gco2_kwh": round(float(post.actual_gco2_kwh.mean()), 2),
        "intensity_diff_naive_gco2_kwh": round(naive, 2),
        "intensity_diff_cuped_gco2_kwh": round(adj, 2),
        "cuped_covariate": "day-ahead forecast intensity (pre-determined)",
        "cuped_variance_reduction_pct": round(var_cut * 100, 1),
        "sequential_monitoring": sequential_first_exclusion(df),
        "error_analysis": {
            "forecast_mae_gco2_kwh": round(float((df.actual_gco2_kwh - df.forecast_gco2_kwh).abs().mean()), 2),
            "forecast_bias_gco2_kwh": round(float((df.actual_gco2_kwh - df.forecast_gco2_kwh).mean()), 2),
            "note": "half hours are autocorrelated, so iid p-values and bootstrap CIs "
                    "are optimistic; treat them as descriptive, not confirmatory",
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
