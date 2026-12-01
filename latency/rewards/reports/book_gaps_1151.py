"""Replay the C12 book capture and six C13 paper models around the 11:51 UTC gaps."""

import json
from datetime import UTC, datetime

from latency.rewards.coverage_0730 import public_minute
from latency.rewards.window_coverage import paper
from latency.rewards.quoter_receipt import HOME, minute_receipt


def observe(tick):
    public = public_minute(tick)
    decision = minute_receipt(HOME, tick)
    probe = decision["probe"]
    models = {}
    sources = {}
    for account, receipt in decision["accounts"].items():
        if receipt["state"] != "accounted":
            raise ValueError(f"Unaccounted minute {tick} for {account}")
        sources[account] = {
            key: receipt[key]
            for key in ("source_minute", "decision_blob_sha256", "audit_sha256")
        }
        for queue, model in receipt["models"].items():
            models[f"{account}/{queue}"] = {
                key: model[key]
                for key in ("placements", "fills", "samples", "known_samples")
            }
    if probe["minute"] != tick:
        raise ValueError("Source minute mismatch")
    return {
        "utc": datetime.fromtimestamp(tick * 60, UTC).isoformat(),
        "public_sweep": public,
        "deduplicated_market_minutes": paper(tick, tick + 1),
        "targeted_sample": {
            key: probe[key]
            for key in ("status", "requested_markets", "valid_pairs", "sent_ms", "received_ms", "scheduled_ms")
        },
        "decisions": sources,
        "models": models,
    }


if __name__ == "__main__":
    start = int(datetime(2026, 12, 1, 11, 49, tzinfo=UTC).timestamp()) // 60
    print(json.dumps([observe(t) for t in range(start, start + 7)], indent=2))
