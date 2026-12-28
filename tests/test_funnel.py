import os
import sys

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
import funnel as fn  # noqa: E402


def _toy():
    # Tiny labelled fixture, not project data.
    return pd.DataFrame({
        "forecast_low": [1, 1, 1, 0, 0, 1, 1, 0, 0, 0],
        "low_carbon": [1, 1, 0, 0, 0, 1, 1, 1, 0, 0],
        "very_low_carbon": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0],
    })


def test_funnel_rates_bounded():
    stages, rates = fn.funnel(_toy())
    assert stages["half_hours"] == 10
    assert stages["actual_low"] >= stages["actual_very_low"]
    assert 0 <= rates["actual_low_rate"] <= 1


def test_funnel_rejects_empty():
    with pytest.raises(ValueError):
        fn.funnel(_toy().iloc[0:0])
