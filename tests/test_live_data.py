import os
import sys
from datetime import datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
import live_data as ld  # noqa: E402


def _payload(actual=80):
    # Tiny labelled fixture at the HTTP boundary only.
    return {"data": [{"from": "2026-12-01T00:00Z", "to": "2026-12-01T00:30Z",
                      "intensity": {"forecast": 90, "actual": actual, "index": "low"}}]}


def test_parse_payload_types_and_thresholds():
    rows = ld.parse_payload(_payload())
    assert rows[0]["actual_gco2_kwh"] == 80.0
    assert rows[0]["low_carbon"] == 1 and rows[0]["very_low_carbon"] == 0


def test_parse_payload_rejects_empty_and_malformed():
    with pytest.raises(ld.LiveDataError):
        ld.parse_payload({"data": []})
    with pytest.raises(ld.LiveDataError):
        ld.parse_payload({"data": [{"from": "bad"}]})
    with pytest.raises(ld.LiveDataError):
        ld.parse_payload(_payload(actual=5000))


def test_fetch_window_fails_loudly_on_http_error(monkeypatch):
    def boom(url, timeout=30.0):
        raise ld.LiveDataError("live fetch failed")
    monkeypatch.setattr(ld, "_get_json", boom)
    with pytest.raises(ld.LiveDataError):
        ld.fetch_window(datetime(2026, 12, 1, tzinfo=timezone.utc),
                        datetime(2026, 12, 2, tzinfo=timezone.utc))
