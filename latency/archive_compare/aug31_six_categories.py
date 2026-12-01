"""Compare six pinned archive partitions across 00:45 UTC in two sealed hours."""

from functools import reduce
from itertools import combinations
import json
from operator import or_

from .aug31_trade_gap import clock, read_sources
from .stale_scan import REVISION


CATEGORIES = ("ai", "business", "crypto", "earnings", "economy", "elections")
PRE = (1 << 45) - 1
POST = ((1 << 60) - 1) ^ PRE


def group(markets, field, span):
    return {cid for cid, row in markets.items() if row[field] & span}


def category_counts(markets):
    trade = reduce(or_, (r[3] for r in markets.values()), 0)
    quote = reduce(or_, (r[2] for r in markets.values()), 0)
    return dict(
        pre_trade_minutes=(trade & PRE).bit_count(),
        post_trade_minutes=(trade & POST).bit_count(),
        pre_quote_minutes=(quote & PRE).bit_count(),
        post_quote_minutes=(quote & POST).bit_count(),
        last_trade_minute_utc=clock(trade.bit_length() - 1) if trade else None,
        post_quote_markets=len(group(markets, 2, POST)),
        post_trade_markets=len(group(markets, 3, POST)),
        pre_trade_markets=len(group(markets, 3, PRE)),
        trade_markets_0044=len(group(markets, 3, 1 << 44)),
        trade_markets_0045=len(group(markets, 3, 1 << 45)),
    )


def compare(crypto, elections):
    out = {}
    for span_key, mask in [
        ("0000_to_0045", PRE),
        ("0044", 1 << 44),
        ("0045", 1 << 45),
        ("0045_to_0100", POST),
    ]:
        by_field = {}
        for field, idx in [("any", 1), ("quotes", 2), ("trades", 3)]:
            a = group(crypto, idx, mask)
            b = group(elections, idx, mask)
            by_field[field] = dict(
                crypto=len(a),
                elections=len(b),
                both=len(a & b),
                crypto_only=len(a - b),
                elections_only=len(b - a),
                union=len(a | b),
            )
        out[span_key] = by_field
    return out


def inspect(day):
    data = {}
    markets = {}
    for c in CATEGORIES:
        _, summary, mask, receipt = read_sources(f"{day}T00", c)
        m = mask["markets"]
        if (
            len(m) != summary["markets"]
            or sum(row[0] for row in m.values()) != receipt["rows"]
            or reduce(or_, (row[1] for row in m.values()), 0)
            != summary["category_mask"]
        ):
            raise ValueError(f"market masks disagree with {day} {c} summary")
        data[c] = dict(**category_counts(m), input=receipt)
        markets[c] = m
    shared = set().union(
        *(a.keys() & b.keys() for a, b in combinations(markets.values(), 2))
    )
    unions = {
        key: len(set().union(*(group(m, field, bits) for m in markets.values())))
        for key, field, bits in [
            ("pre_trade_markets", 3, PRE),
            ("post_trade_markets", 3, POST),
            ("post_quote_markets", 2, POST),
        ]
    }
    return dict(
        date_utc=day,
        categories=data,
        markets_in_multiple_categories=len(shared),
        combined=unions,
        crypto_elections=compare(markets["crypto"], markets["elections"]),
    )


if __name__ == "__main__":
    report = dict(
        archive_revision=REVISION,
        receive_clock="timestamp + recv_lag_ms, UTC",
        pre_utc_half_open=["00:00", "00:45"],
        post_utc_half_open=["00:45", "01:00"],
        source_day=inspect("2026-08-31"),
        control_day=inspect("2026-08-26"),
    )
    print(json.dumps(report, sort_keys=True, indent=2))
