"""Pub/Sub-style streaming of live observations.

A minimal publisher/subscriber mirroring Pub/Sub semantics (topic ->
subscription -> pull, with ack). Locally it streams the live observation
parquet through an in-process topic and lands newline JSON, the shape a
warehouse streaming insert ingests. The observations themselves are real
UK carbon intensity half hours fetched by src/live_data.py.
"""
from __future__ import annotations

import json
import queue
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


class Topic:
    def __init__(self, name: str) -> None:
        self.name = name
        self._subs: list[queue.Queue] = []

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        self._subs.append(q)
        return q

    def publish(self, message: dict) -> None:
        data = json.dumps(message, default=str).encode("utf-8")
        for q in self._subs:
            q.put(data)


def stream_events(events_path: Path | None = None, land_path: Path | None = None,
                  max_messages: int | None = None) -> int:
    events_path = events_path or ROOT / "data" / "events.parquet"
    land_path = land_path or ROOT / "data" / "stream_landed.jsonl"
    if not events_path.exists():
        raise FileNotFoundError(f"{events_path} missing - run src/generate_events.py first (live fetch)")
    df = pd.read_parquet(events_path)
    if max_messages:
        df = df.head(max_messages)
    topic = Topic("carbon-intensity-observations")
    sub = topic.subscribe()
    n = 0
    with open(land_path, "w", encoding="utf-8") as sink:
        for rec in df.to_dict("records"):
            topic.publish(rec)
            msg = sub.get_nowait()
            sink.write(msg.decode("utf-8") + "\n")
            n += 1
    return n


if __name__ == "__main__":
    print(f"streamed {stream_events():,} live observations through the topic -> data/stream_landed.jsonl")
