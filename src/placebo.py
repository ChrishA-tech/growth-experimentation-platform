"""A randomised check on real data: assign whole days to two groups at random when no effect exists.

Because the assignment is random and nothing was changed, every "significant" result is a false alarm. A sound
5% test should raise one about 5% of the time. The same draws with a known effect added show each method's power.

Methods compared, all two-sided at 5%:
  half-hour t-test   treats 48 readings a day as independent, which they are not
  day t-test         one mean per day, the unit that was randomised
  day test + CUPED   the same, adjusted for the day before, which is fixed before the day is assigned

Usage: python src/placebo.py   (fetches live data, writes outputs/placebo.json)
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import live_data as ld

ROOT = Path(__file__).resolve().parent.parent
DAYS = 182
EFFECT = -15.0  # gCO2/kWh added to the treated days in the power check
DRAWS = 4000


def daily_table(rows: list[dict]) -> pd.DataFrame:
    """One row per complete-enough day (at least 40 of 48 readings) whose previous day is also present."""
    df = pd.DataFrame(rows)
    df["day"] = pd.to_datetime(df["slot_start"], utc=True).dt.floor("D")
    g = df.groupby("day")["actual_gco2_kwh"]
    days = pd.DataFrame({"mean": g.mean(), "var": g.var(ddof=1), "n": g.size()})
    days = days[days["n"] >= 40]
    days["before"] = days["mean"].reindex(days.index - pd.Timedelta(days=1)).to_numpy()
    return days.dropna().reset_index()


def welch(a: np.ndarray, b: np.ndarray) -> float:
    return float(stats.ttest_ind(a, b, equal_var=False).pvalue)


def cuped_values(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Remove the part of y explained by x. x is fixed before assignment, so a pooled slope is unbiased."""
    return y - np.cov(x, y)[0, 1] / np.var(x, ddof=1) * (x - x.mean())


def half_hour_p(days: pd.DataFrame, treated: np.ndarray, shift: float) -> float:
    """Welch test on all half hours, rebuilt from each day's mean, variance and count."""
    parts = []
    for mask, move in ((treated, shift), (~treated, 0.0)):
        d = days[mask]
        n, mean = d["n"].sum(), np.average(d["mean"], weights=d["n"])
        var = (((d["n"] - 1) * d["var"]).sum() + (d["n"] * (d["mean"] - mean) ** 2).sum()) / (n - 1)
        parts.append((mean + move, var / n, n))
    (m1, v1, n1), (m0, v0, n0) = parts
    dof = (v1 + v0) ** 2 / (v1**2 / (n1 - 1) + v0**2 / (n0 - 1))
    return float(2 * stats.t.sf(abs(m1 - m0) / np.sqrt(v1 + v0), dof))


def run(days: pd.DataFrame, draws: int = DRAWS, effect: float = EFFECT, seed: int = 7) -> dict:
    if len(days) < 40:
        raise ValueError("the placebo check needs at least 40 days")
    rng, y, x = np.random.default_rng(seed), days["mean"].to_numpy(), days["before"].to_numpy()
    hits = {m: {"false_alarm": 0, "power": 0} for m in ("half-hour t-test", "day t-test", "day test + CUPED")}
    for _ in range(draws):
        treated = np.zeros(len(y), dtype=bool)
        treated[rng.permutation(len(y))[: len(y) // 2]] = True
        for key, shift in (("false_alarm", 0.0), ("power", effect)):
            moved = y + shift * treated
            adjusted = cuped_values(moved, x)
            hits["half-hour t-test"][key] += half_hour_p(days, treated, shift) < 0.05
            hits["day t-test"][key] += welch(moved[treated], moved[~treated]) < 0.05
            hits["day test + CUPED"][key] += welch(adjusted[treated], adjusted[~treated]) < 0.05
    return {
        "days": int(len(y)), "random_assignments": draws, "added_effect_gco2_kwh": effect,
        "methods": {m: {f"{k}_pct": round(100 * v / draws, 1) for k, v in h.items()} for m, h in hits.items()},
        "variance_removed_by_cuped_pct": round(100 * (1 - np.var(cuped_values(y, x)) / np.var(y)), 1),
        "day_to_day_correlation": round(float(np.corrcoef(x, y)[0, 1]), 2),
    }


def main() -> None:
    start, end = ld.default_window(days=DAYS)
    report = {"source": f"{ld.API_BASE}/{start:%Y-%m-%dT%H:%MZ}/{end:%Y-%m-%dT%H:%MZ}",
              "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              **run(daily_table(ld.fetch_window(start, end)))}
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "outputs" / "placebo.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PLACEBO " + json.dumps(report))


if __name__ == "__main__":
    main()
