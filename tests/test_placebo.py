import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))
import placebo as pl  # noqa: E402
from scipy import stats  # noqa: E402


def _rows(days=60, seed=0):
    # Tiny labelled fixture: days differ from each other, half hours within a day are alike.
    rng = np.random.default_rng(seed)
    level = 150.0
    rows = []
    for d in range(days):
        level = 150 + 0.7 * (level - 150) + rng.normal(0, 30)
        for h in range(48):
            t = pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(days=d, minutes=30 * h)
            rows.append({"slot_start": t.isoformat(), "actual_gco2_kwh": level + rng.normal(0, 5)})
    return rows


def test_half_hour_test_matches_scipy_on_the_raw_readings():
    rows = _rows(12)
    days = pl.daily_table(rows)
    treated = np.arange(len(days)) % 2 == 0
    raw = pd.DataFrame(rows)
    raw["day"] = pd.to_datetime(raw["slot_start"], utc=True).dt.floor("D")
    on = raw["day"].isin(days["day"][treated])
    off = raw["day"].isin(days["day"][~treated])
    expected = stats.ttest_ind(raw.loc[on, "actual_gco2_kwh"], raw.loc[off, "actual_gco2_kwh"], equal_var=False).pvalue
    assert pl.half_hour_p(days, treated, 0.0) == pytest.approx(expected, rel=1e-6)


def test_only_the_day_level_tests_keep_the_false_alarm_rate():
    m = pl.run(pl.daily_table(_rows()), draws=600)["methods"]
    assert m["half-hour t-test"]["false_alarm_pct"] > 40
    assert m["day t-test"]["false_alarm_pct"] < 9
    assert m["day test + CUPED"]["false_alarm_pct"] < 9
    assert m["day test + CUPED"]["power_pct"] > m["day t-test"]["power_pct"]


def test_first_day_has_no_covariate_and_is_dropped():
    assert len(pl.daily_table(_rows(10))) == 9
    with pytest.raises(ValueError):
        pl.run(pl.daily_table(_rows(10)))
