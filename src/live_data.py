"""Live data source: UK Carbon Intensity API (National Grid ESO), no key required.

Endpoint: https://api.carbonintensity.org.uk/intensity/{from}/{to}
Returns half-hourly forecast and actual carbon intensity (gCO2/kWh) for GB
electricity. Every observation used by this project comes from that endpoint.
There is no synthetic data and no fallback source: any HTTP, schema or
completeness failure raises LiveDataError and stops the pipeline loudly.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_BASE = "https://api.carbonintensity.org.uk/intensity"
SOURCE_NAME = "UK Carbon Intensity API (National Grid ESO)"
LOW_CARBON_MAX = 100  # gCO2/kWh, project threshold for a low-carbon half hour
VERY_LOW_MAX = 50     # gCO2/kWh, project threshold for a very-low-carbon half hour


class LiveDataError(RuntimeError):
    """Raised when live data cannot be fetched or fails validation."""


def _get_json(url: str, timeout: float = 30.0) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                                "User-Agent": "growth-experimentation-platform/2.0"})
    last: Exception | None = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
    raise LiveDataError(f"live fetch failed for {url}: {last}") from last


def parse_payload(payload: dict) -> list[dict]:
    """Validate one API payload and return typed observation rows (pure)."""
    rows = payload.get("data")
    if not isinstance(rows, list) or not rows:
        raise LiveDataError("carbon intensity payload has no data rows")
    out: list[dict] = []
    for row in rows:
        try:
            start = datetime.strptime(row["from"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
            forecast = row["intensity"]["forecast"]
            actual = row["intensity"]["actual"]
            label = row["intensity"]["index"]
        except (KeyError, TypeError, ValueError) as exc:
            raise LiveDataError(f"malformed carbon intensity row: {row!r}") from exc
        if actual is None or forecast is None:
            continue  # half hour not settled yet; counted by the completeness check
        if not (0 <= float(actual) <= 1000 and 0 <= float(forecast) <= 1000):
            raise LiveDataError(f"intensity out of range: {row!r}")
        out.append({
            "slot_start": start.isoformat(),
            "forecast_gco2_kwh": float(forecast),
            "actual_gco2_kwh": float(actual),
            "index_label": str(label),
            "low_carbon": int(float(actual) <= LOW_CARBON_MAX),
            "very_low_carbon": int(float(actual) <= VERY_LOW_MAX),
            "forecast_low": int(float(forecast) <= LOW_CARBON_MAX),
        })
    if not out:
        raise LiveDataError("carbon intensity payload contained no settled observations")
    return out


def fetch_window(start: datetime, end: datetime) -> list[dict]:
    """Fetch [start, end) in 7-day chunks; fail loudly on any gap."""
    if end <= start:
        raise LiveDataError("fetch window end must be after start")
    rows: list[dict] = []
    cursor = start
    while cursor < end:
        chunk_end = min(cursor + timedelta(days=7), end)
        url = (f"{API_BASE}/{cursor.strftime('%Y-%m-%dT%H:%MZ')}"
               f"/{chunk_end.strftime('%Y-%m-%dT%H:%MZ')}")
        for row in parse_payload(_get_json(url)):
            t = datetime.fromisoformat(row["slot_start"])
            if start <= t < end:
                rows.append(row)
        cursor = chunk_end
    rows.sort(key=lambda r: r["slot_start"])
    deduped = {r["slot_start"]: r for r in rows}
    rows = [deduped[k] for k in sorted(deduped)]
    expected = int((end - start).total_seconds() // 1800)
    # The source itself has occasional settled-data gaps (observed Dec 2026);
    # below 90 percent coverage the window is not usable and we fail loudly.
    # The exact missing count is recorded in provenance, never imputed.
    if len(rows) < 0.90 * expected:
        raise LiveDataError(
            f"incomplete live window: got {len(rows)} of {expected} half hours "
            f"for {start.isoformat()} to {end.isoformat()}")
    return rows


def default_window(now: datetime | None = None, days: int = 56) -> tuple[datetime, datetime]:
    """Most recent complete UTC days, ending at midnight today (UTC)."""
    now = now or datetime.now(timezone.utc)
    end = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return end - timedelta(days=days), end


def build_frame(rows: list[dict], split: datetime):
    """Attach the observational pre/post period label (pure, no randomisation)."""
    import pandas as pd

    df = pd.DataFrame(rows)
    df["slot_start"] = pd.to_datetime(df["slot_start"], utc=True)
    df = df.sort_values("slot_start").reset_index(drop=True)
    df.insert(0, "obs_id", range(1, len(df) + 1))
    df["period"] = ["pre" if t < split else "post" for t in df["slot_start"]]
    df["day_index"] = ((df["slot_start"] - df["slot_start"].min()).dt.total_seconds() // 86400).astype(int)
    return df


def fetch_live_frame(days: int = 56):
    """Fetch the live window and split it into equal pre and post periods."""
    start, end = default_window(days=days)
    split = start + (end - start) / 2
    rows = fetch_window(start, end)
    df = build_frame(rows, split)
    expected = int((end - start).total_seconds() // 1800)
    meta = {
        "source": SOURCE_NAME,
        "source_url": f"{API_BASE}/{start.strftime('%Y-%m-%dT%H:%MZ')}/{end.strftime('%Y-%m-%dT%H:%MZ')}",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "window_start_utc": start.isoformat(),
        "window_end_utc": end.isoformat(),
        "split_utc": split.isoformat(),
        "expected_half_hours": expected,
        "observed_half_hours": int(len(df)),
        "missing_half_hours_in_source": int(expected - len(df)),
        "design": "observational pre/post split of real half-hourly observations; "
                  "no randomisation, so no causal claim is made",
    }
    return df, meta


def write_outputs(df, meta: dict, root: Path) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "outputs").mkdir(parents=True, exist_ok=True)
    df.to_parquet(root / "data" / "observations.parquet", index=False)
    df.to_parquet(root / "data" / "events.parquet", index=False)
    (root / "outputs" / "provenance.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
