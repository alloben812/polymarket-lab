"""Locate the Aug 26 archive gap across every published market category."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .aug26_all_categories_0403 import inspect
from .aug26_all_categories_0500 import hour_coverage
from .aug31_trade_gap import read_sources
from .stale_scan import REVISION


def utc_minute(hour, minute):
    return datetime.fromisoformat(hour).replace(tzinfo=UTC) + timedelta(minutes=minute)


def recovery_counts(coverage, recovery):
    hour = coverage["hour"]
    minutes = range(max(0, recovery - 1), min(60, recovery + 3))
    quotes = {minute: set() for minute in minutes}
    trades = {minute: set() for minute in minutes}
    first_by_category = {}
    for category in coverage["published_categories"]:
        _, _, mask, _ = read_sources(hour, category)
        trade_minutes = 0
        for cid, (_, _, quote_mask, trade_mask) in mask["markets"].items():
            trade_minutes |= trade_mask
            for minute in minutes:
                if quote_mask & (1 << minute):
                    quotes[minute].add(cid)
                if trade_mask & (1 << minute):
                    trades[minute].add(cid)
        first_by_category[category] = next(
            (m for m in range(60) if trade_minutes & (1 << m)), None
        )
    return first_by_category, {
        utc_minute(hour, minute).isoformat(): {
            "quoted_markets": len(quotes[minute]),
            "traded_markets": len(trades[minute]),
        }
        for minute in minutes
    }


def gap_quote_counts(hour_windows, categories):
    all_quoted = set()
    markets_per_minute, categories_per_minute = [], []
    for hour, minutes in hour_windows:
        selected = sum(1 << minute for minute in minutes)
        markets, category_counts = {}, [0] * 60
        for category in categories:
            _, _, mask, _ = read_sources(hour, category)
            category_quotes = 0
            for cid, (_, _, quote_mask, _) in mask["markets"].items():
                quote_minutes = quote_mask & selected
                if quote_minutes:
                    markets[cid] = markets.get(cid, 0) | quote_minutes
                    category_quotes |= quote_minutes
            for minute in minutes:
                category_counts[minute] += bool(category_quotes & (1 << minute))
        all_quoted.update(markets)
        counts = [0] * 60
        for bits in markets.values():
            while bits:
                lowest = bits & -bits
                counts[lowest.bit_length() - 1] += 1
                bits ^= lowest
        markets_per_minute.extend(counts[m] for m in minutes)
        categories_per_minute.extend(category_counts[m] for m in minutes)
    return {
        "distinct_quoted_markets": len(all_quoted),
        "markets_per_minute_min_max": [
            min(markets_per_minute),
            max(markets_per_minute),
        ],
        "categories_per_minute_min_max": [
            min(categories_per_minute),
            max(categories_per_minute),
        ],
        "minutes_with_quotes": sum(n > 0 for n in markets_per_minute),
    }


def hour_totals(part):
    return {
        k: v for k, v in part.items() if k not in {"categories", "published_categories"}
    } | {
        "categories_checked": sorted(part["categories"]),
        "categories_published": len(part["published_categories"]),
    }


def report():
    with transfer_lock(DATA):
        first = inspect("2026-08-26T04")
        middle = [hour_coverage(f"2026-08-26T{hour}") for hour in ("05", "06")]
        last = hour_coverage("2026-08-26T07")
        recovery = min(last["minutes_with_trades"])
        category_recovery, edges = recovery_counts(last, recovery)
        previous = max(first["minutes_with_trades"])
        roster = sorted(first["category_counts"])
        window_quotes = gap_quote_counts(
            [
                (first["hour"], range(previous + 1, 60)),
                *((p["hour"], range(60)) for p in middle),
                (last["hour"], range(recovery)),
            ],
            roster,
        )
        control = hour_coverage("2026-09-03T06")
        matched = hour_coverage("2026-09-03T07", only=["crypto"])
    if any(sorted(p["categories"]) != roster for p in [*middle, last]):
        raise ValueError("August categories differ between adjacent hours")
    if previous != 2 or not set(range(previous + 1, 60)) <= set(
        first["minutes_with_quotes"]
    ):
        raise ValueError("Published opening boundary or its quote coverage changed")
    if any(p["minutes_with_trades"] for p in middle) or any(
        p["quote_minutes"] != 60 for p in [*middle, last]
    ):
        raise ValueError("Incomplete gap or quote coverage")
    if min(m for m in category_recovery.values() if m is not None) != recovery:
        raise ValueError(
            "Category recovery does not match the union of the minute masks"
        )
    for minute in (previous, previous + 1):
        label = f"{minute:02d}"
        edges[utc_minute(first["hour"], minute).isoformat()] = {
            "quoted_markets": first["unique_cids"][f"quotes_{label}"],
            "traded_markets": first["unique_cids"][f"trades_{label}"],
        }
    start = utc_minute(first["hour"], previous + 1)
    end = utc_minute(last["hour"], recovery)
    hashes = {
        p["hour"]: p["input_bundle_sha256"]
        for p in [first, *middle, last, control, matched]
    }
    input_hash = sha256(
        json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if input_hash != "097d13fb481bfdf815b2797887155645b7320c9e31beb6299e709693c84eafb3":
        raise ValueError("Source fingerprints changed")
    duration = (end - start) // timedelta(minutes=1)
    if window_quotes["minutes_with_quotes"] != duration:
        raise ValueError(
            "Market-level quote coverage differs from the hour-level union"
        )
    return {
        "revision": REVISION,
        "time_basis": "archive receive minute UTC (timestamp + recv_lag_ms)",
        "previous_print_minute": utc_minute(first["hour"], previous).isoformat(),
        "first_absent_minute": start.isoformat(),
        "first_subsequent_print_minute": end.isoformat(),
        "consecutive_minutes_without_prints": duration,
        "quotes_in_gap": window_quotes,
        "input_bundle_sha256": input_hash,
        "boundary_markets": edges,
        "first_print_minute_in_07_hour_by_category": category_recovery,
        "august_whole_hours": [hour_totals(p) for p in [*middle, last]],
        "september_controls": [hour_totals(control), hour_totals(matched)],
        "inputs_sha256_by_hour": hashes,
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
