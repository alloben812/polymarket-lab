"""Bound the Aug 31 all-category gap using the published 00Z receipt and sealed 01Z masks."""

import argparse
from functools import reduce
from hashlib import sha256
import json
from operator import or_
from pathlib import Path

from .aug31_six_categories import group
from .aug31_trade_gap import clock, read_sources
from .stale_scan import OUT, REVISION


PRIOR = "8fec37860552c7b7dc1f707b99e14f43a7e06374edb75b773e86cdd688f1a079"
TAPES = "edb3ba934cca8ed9ee9b5efdcf8cebf64dfd858937882b0ab8024b3ac5068a34"


def verified_json(path, digest):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Published receipt differs at {path.name}")
    return json.loads(raw)


def following_hour(previous):
    hour = previous["hour"][:-2] + "01"
    raw = (OUT / "manifests" / (hour + ".json")).read_bytes()
    categories = sorted(r["category"] for r in json.loads(raw)["files"])
    if len(categories) != 17 or set(categories) != previous["categories"].keys():
        raise ValueError(
            "Expected the same 17 unique categories as in the published receipt"
        )
    counts, inputs = {}, {}
    first_ten_quotes, first_ten_trades = set(), set()
    trade_by_minute = [set() for _ in range(12)]
    quote_by_minute = [set() for _ in range(12)]
    for category in categories:
        _, summary, mask, proof = read_sources(hour, category)
        markets = mask["markets"]
        if (
            len(markets) != summary["markets"]
            or sum(r[0] for r in markets.values()) != proof["rows"]
            or reduce(or_, (r[1] for r in markets.values()), 0)
            != summary["category_mask"]
        ):
            raise ValueError(f"Inconsistent {category} minute table for {hour}")
        trades, quotes = (
            reduce(or_, (r[idx] for r in markets.values()), 0) for idx in (3, 2)
        )
        first = (trades & -trades).bit_length() - 1 if trades else None
        counts[category] = dict(
            last_trade_00=previous["categories"][category]["last_trade_minute_utc"],
            first_trade_01=clock(60 + first) if first is not None else None,
            cids_first=len(group(markets, 3, 1 << first)) if first is not None else 0,
            trading_minutes=trades.bit_count(),
            quote_minutes=quotes.bit_count(),
        )
        for minute, (printed, quoted) in enumerate(
            zip(trade_by_minute, quote_by_minute)
        ):
            printed.update(group(markets, 3, 1 << minute))
            quoted.update(group(markets, 2, 1 << minute))
        first_ten_quotes.update(group(markets, 2, (1 << 10) - 1))
        first_ten_trades.update(group(markets, 3, (1 << 10) - 1))
        inputs[category] = [proof["summary_sha256"], proof["mask_sha256"]]
    return dict(
        hour=hour,
        categories=counts,
        manifest_sha256=sha256(raw).hexdigest(),
        summary_mask_sha256=inputs,
        distinct_cids_first_ten=dict(
            quotes=len(first_ten_quotes), trades=len(first_ten_trades)
        ),
        minute_cids={
            clock(60 + i): dict(trades=len(t), quotes=len(q))
            for i, (t, q) in enumerate(zip(trade_by_minute, quote_by_minute))
        },
    )


def measure(previous):
    old = verified_json(previous, PRIOR)
    days = {key: following_hour(value) for key, value in old.items()}
    before = old["source_day"]
    after = days["source_day"]
    last = max(
        v["last_trade_minute_utc"]
        for v in before["categories"].values()
        if v["last_trade_minute_utc"]
    )
    first = min(k for k, v in after["minute_cids"].items() if v["trades"])
    if (
        last != "00:44"
        or first != "01:10"
        or before["totals"]["post_trade_markets"]["distinct_max"] != 0
    ):
        raise ValueError("Inspected boundary differs from the published gap")
    c8 = verified_json(
        Path(__file__).with_name("aug31_sports_weather_tapes.json"), TAPES
    )
    return dict(
        revision=REVISION,
        earlier_receipt_sha256=PRIOR,
        last_before=last,
        first_after=first,
        absent_complete_minutes=60 + int(first[-2:]) - int(last[-2:]) - 1,
        previous_0044_category_market_pairs=before["totals"]["trade_markets_0044"][
            "category_sum"
        ],
        c8_receipt_sha256=TAPES,
        c8_first_provider_seconds={
            c: info["windows"][-1]["first_utc"] for c, info in c8.items()
        },
        **days,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous_00z_receipt", type=Path)
    print(
        json.dumps(
            measure(parser.parse_args().previous_00z_receipt), indent=2, sort_keys=True
        )
    )
