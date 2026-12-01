"""Reconcile direct BUY YES and complementary SELL NO prints at the pre-release YES ask."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from latency.market_capture import VOLUME_WINDOW_MS


def at_old_ask(at, received, event, outcome, ask):
    if event.get("event_type") != "last_trade_price" or received < at or ask is None:
        return None
    price = Decimal(event["price"])
    equivalent = price if outcome == "Yes" else 1 - price
    if equivalent != Decimal(ask):
        return None
    direction = "BUY" if outcome == "Yes" else "SELL"
    if event.get("side") not in (None, direction):
        return None
    stamp = event.get("timestamp")
    if stamp is not None and Decimal(stamp) < at:
        return None
    size = event.get("size")
    if size is not None and Decimal(size) <= 0:
        return None
    return dict(
        received_ms=received,
        exchange_ms=stamp,
        price=event["price"],
        size=size,
        confirmed=event.get("side") == direction
        and size is not None
        and stamp is not None,
    )


def report(attempt):
    summary_bytes = (attempt / "summary.json").read_bytes()
    summary = json.loads(summary_bytes)
    at, tokens = summary["release_ms"], summary["tokens"]
    buckets = {}
    for row in tokens.values():
        bucket = buckets.setdefault(row["market_id"], {"label": row["label"]})
        side = row["outcome"]
        baseline_key = "ask" if side == "Yes" else "bid"
        quote = row["baseline"].get(baseline_key) or {}
        bucket["old_yes_ask" if side == "Yes" else "old_no_bid"] = quote.get("price")
        bucket[side] = dict(
            first_confirmed=None,
            first_unclassified=None,
            unclassified_possible_10s=0,
            messages_10s=0,
            raw_shares_10s=Decimal(0),
            coverage_10s=row["protocol_volume_10s"]["coverage"],
        )
    raw_hash, kinds = sha256(), Counter()
    with (attempt / "market.jsonl").open("rb") as source:
        for line in source:
            raw_hash.update(line)
            envelope = json.loads(line)
            kinds[envelope["record"]] += 1
            for event in envelope.get("events", []):
                row = tokens[event["asset_id"]]
                bucket = buckets[row["market_id"]]
                side = row["outcome"]
                hit = at_old_ask(
                    at, envelope["received_ms"], event, side, bucket.get("old_yes_ask")
                )
                if hit is None:
                    continue
                measures = bucket[side]
                key = "first_confirmed" if hit["confirmed"] else "first_unclassified"
                if measures[key] is None:
                    measures[key] = hit
                if (
                    hit["exchange_ms"] is not None
                    and Decimal(hit["exchange_ms"]) >= at + VOLUME_WINDOW_MS
                ):
                    continue
                if hit["confirmed"]:
                    measures["messages_10s"] += 1
                    measures["raw_shares_10s"] += Decimal(hit["size"])
                else:
                    measures["unclassified_possible_10s"] += 1
    return dict(
        release_ms=at,
        records=kinds,
        market_sha256=raw_hash.hexdigest(),
        summary_sha256=sha256(summary_bytes).hexdigest(),
        markets=buckets,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.attempt), indent=2, sort_keys=True, default=str))
