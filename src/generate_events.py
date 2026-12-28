"""Legacy CI entry point, now fetching LIVE data (filename kept for CI).

Previously this generated synthetic users. It now downloads real half-hourly
UK carbon intensity observations via src/live_data.py and writes
data/observations.parquet and data/events.parquet. No synthetic rows exist.
"""
from pathlib import Path

from live_data import fetch_live_frame, write_outputs

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    df, meta = fetch_live_frame()
    write_outputs(df, meta, ROOT)
    print(f"fetched {len(df)} live half-hourly observations "
          f"({meta['window_start_utc']} to {meta['window_end_utc']}) from {meta['source']}")
    print(df.groupby("period").size().to_dict())


if __name__ == "__main__":
    main()
