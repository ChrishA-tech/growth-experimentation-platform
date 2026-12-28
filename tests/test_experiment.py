import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
import experiment as ex  # noqa: E402


def _periods(seed=0):
    # Tiny labelled fixture: 28 days a period, strong day effects.
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(56):
        level = rng.normal(150, 30)
        rows += [{"day_index": d, "period": "pre" if d < 28 else "post", "v": level + rng.normal(0, 5)} for _ in range(48)]
    return pd.DataFrame(rows)


def test_interval_respects_days():
    df = _periods()
    lo, hi = ex.day_bootstrap_diff(df, "v")
    assert hi - lo > 15  # resampling half hours as if independent would give about 4
    assert lo < 0 < hi


def test_adjustment_removes_a_change_the_forecast_already_showed():
    rng = np.random.default_rng(0)
    group = np.repeat(["pre", "post"], 5000)
    x = rng.normal(100, 30, 10000) + np.where(group == "post", 20, 0)
    y = x + rng.normal(0, 5, 10000)
    raw, adjusted, explained = ex.forecast_adjusted(y, x, group)
    assert raw == pytest.approx(20, abs=2) and adjusted == pytest.approx(0, abs=0.5) and explained > 0.9
    with pytest.raises(ValueError):
        ex.forecast_adjusted(y, np.ones(10000), group)


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "outputs/results.json")),
                    reason="run the live pipeline first")
def test_live_results_have_provenance_and_baseline():
    d = json.load(open(os.path.join(ROOT, "outputs/results.json")))
    assert "carbonintensity" in d["provenance"]["source_url"]
    assert d["provenance"]["retrieved_at_utc"]
    r = d["results"]
    assert r["n_pre"] >= 1000 and r["n_post"] >= 1000
    assert "baseline_forecast_low_share_pre" in r
    assert "no causal claim" in r["design"]
