import json
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
import experiment as ex  # noqa: E402


def test_two_prop_detects_known_difference():
    # Tiny labelled fixture: 10pp difference on large counts must be significant.
    diff, p, z = ex.two_prop(4000, 10000, 5000, 10000)
    assert diff == pytest.approx(0.10, abs=1e-9)
    assert p < 1e-6


def test_cuped_preserves_difference_and_cuts_variance():
    # Tiny labelled fixture with a strong pre-determined covariate.
    rng = np.random.default_rng(0)
    n = 20000
    x = rng.normal(100, 30, n)                       # forecast-like covariate
    group = np.where(rng.random(n) < 0.5, "post", "pre")
    eff = np.where(group == "post", 5.0, 0.0)
    y = x + eff + rng.normal(0, 5, n)                # actual tracks forecast
    naive, adj, cut = ex.cuped(y, x, group)
    assert adj == pytest.approx(5.0, abs=1.0)
    assert cut > 0.5


def test_mde_positive_and_small_for_large_n():
    assert 0 < ex.power_mde(0.4, 1344) < 0.06
    with pytest.raises(ValueError):
        ex.power_mde(0.0, 100)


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
