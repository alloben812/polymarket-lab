"""Reproduce the bounded Aug 31 gap from sealed minute masks in the crypto archive."""

import argparse
import gzip
from hashlib import sha256
import json

from .stale_report import between_observations, coverage_path, part_path
from .stale_scan import OUT, REVISION, accepted


def digest(raw):
    return sha256(raw).hexdigest()


def read_sources(key, category="crypto"):
    manifest_bytes = (OUT / "manifests" / (key + ".json")).read_bytes()
    manifest = json.loads(manifest_bytes)
    (source,) = [f for f in manifest["files"] if f["category"] == category]
    summary_bytes = coverage_path(key, category).read_bytes()
    summary = json.loads(summary_bytes)
    mask_bytes = part_path(key, source).read_bytes()
    mask = json.loads(gzip.decompress(mask_bytes))
    if not (
        manifest["revision"] == REVISION
        and manifest["hour"] == summary["hour"] == mask["hour"] == key
        and mask["category"] == summary["category"] == category
        and source["sha256"] == mask["sha256"]
        and source["file"] == mask["file"]
        and mask["manifest_sha256"] == manifest["manifest_sha256"]
        and summary["parts"] == 1
        and summary["rows"] == source["rows"] == mask["input"] == mask["inside"]
        and summary["btc"] == mask["btc"]
    ):
        raise ValueError(f"coverage does not match the pinned manifest: {key}")
    fingerprint = dict(
        hour=key,
        rows=source["rows"],
        parquet_sha256=source["sha256"],
        local_manifest_sha256=digest(manifest_bytes),
        summary_sha256=digest(summary_bytes),
        mask_sha256=digest(mask_bytes),
    )
    return manifest, summary, mask, fingerprint


def read_hour(hour, day="2026-08-31"):
    key = f"{day}T{hour:02d}"
    manifest, _, mask, fingerprint = read_sources(key)
    minutes = {}
    for target in manifest["targets"]:
        start = target["start_ms"]
        market = target["market"]
        if not (
            market
            and market["slug"] == target["slug"]
            and market["start_ms"] == start
            and target["acceptance_known"]
            and accepted(market, start)
        ):
            raise ValueError(f"BTC market hours not confirmed: {target['slug']}")
        cid = market["cid"].removeprefix("0x")
        rows = mask["btc"].get(cid, [[0, 0, 0]] * 5)
        for i, counts in enumerate(rows):
            minutes[start // 60000 % 1440 + i] = (target["slug"], counts)
    if set(minutes) != set(range(hour * 60, (hour + 1) * 60)):
        raise ValueError(f"BTC windows do not cover {key}")
    return mask["markets"], minutes, fingerprint


def clock(minute):
    return f"{minute // 60:02d}:{minute % 60:02d}"


def measure():
    quotes, trades, btc, fingerprints = {}, {}, {}, []
    trade_mask = 0
    for hour in range(6, 11):
        markets, targets, source = read_hour(hour)
        btc.update(targets)
        fingerprints.append(source)
        for i in range(60):
            minute, bit = hour * 60 + i, 1 << i
            quotes[minute] = {cid for cid, row in markets.items() if row[2] & bit}
            trades[minute] = {cid for cid, row in markets.items() if row[3] & bit}
            if trades[minute]:
                trade_mask |= 1 << minute
    start, end = max(
        between_observations(trade_mask), key=lambda span: span[1] - span[0]
    )
    window = range(start, end)
    third = [k for k in window if k % 5 == 2]
    by_minute = {}
    for k in (start - 1, start, end - 1, end, end + 1):
        slug, (other, book, trade) = btc[k]
        by_minute[clock(k)] = dict(
            markets_with_quotes=len(quotes[k]),
            markets_with_trades=len(trades[k]),
            target_btc_slug=slug,
            btc_other_rows=other,
            btc_quote_rows=book,
            btc_trade_rows=trade,
        )
    return dict(
        date_utc="2026-08-31",
        received_time_basis="timestamp + recv_lag_ms",
        archive_revision=REVISION,
        first_absent=clock(start),
        first_after=clock(end),
        absent_minutes=len(window),
        minutes_with_quotes=sum(bool(quotes[k]) for k in window),
        min_quoted_markets=min(len(quotes[k]) for k in window),
        max_quoted_markets=max(len(quotes[k]) for k in window),
        distinct_quoted_markets=len(set().union(*(quotes[k] for k in window))),
        markets_with_print_in_first_minute_after=sorted(trades[end]),
        recovery_markets_with_quotes_same_minute=len(trades[end] & quotes[end]),
        recovery_markets_with_quotes_previous_minute=len(trades[end] & quotes[end - 1]),
        bounded_btc=dict(
            unique_open_windows=len({btc[k][0] for k in window}),
            empty_minutes=sum(not any(btc[k][1]) for k in window),
            quote_minutes=sum(btc[k][1][1] > 0 for k in window),
            quote_rows=sum(btc[k][1][1] for k in window),
            trade_rows=sum(btc[k][1][2] for k in window),
            third_minutes=len(third),
            third_empty=sum(not any(btc[k][1]) for k in third),
            third_with_quotes={clock(k): btc[k][1][1] for k in third if btc[k][1][1]},
        ),
        boundary_minutes=by_minute,
        sealed_hours=fingerprints,
    )


def september_control():
    """Measure a separate date at the UTC minutes fixed by the Aug 31 evidence."""
    evidence = measure()

    def minutes(clock_value):
        h, m = map(int, clock_value.split(":"))
        return 60 * h + m

    start = minutes(evidence["first_absent"])
    end = minutes(evidence["first_after"])
    excluded = evidence["bounded_btc"]["third_with_quotes"]
    minutes_with_print = 0
    third_btc = {}
    fingerprints = []
    for hour in range(start // 60, (end - 1) // 60 + 1):
        markets, btc, source = read_hour(hour, "2026-09-03")
        fingerprints.append(source)
        trade_mask = 0
        for row in markets.values():
            trade_mask |= row[3]
        for minute in range(max(60 * hour, start), min(end, (hour + 1) * 60)):
            minutes_with_print += bool(trade_mask & (1 << (minute % 60)))
            if minute % 5 == 2 and clock(minute) not in excluded:
                slug, (_, quotes, trade_rows) = btc[minute]
                third_btc[clock(minute)] = dict(
                    slug=slug, quote_rows=quotes, trade_rows=trade_rows
                )
    return dict(
        date_utc="2026-09-03",
        from_utc=clock(start),
        until_exclusive_utc=clock(end),
        minutes=end - start,
        crypto_minutes_with_print=minutes_with_print,
        btc_third_minutes=len(third_btc),
        third_with_quotes_and_prints=sum(
            v["quote_rows"] > 0 and v["trade_rows"] > 0 for v in third_btc.values()
        ),
        btc_third_by_minute=third_btc,
        sealed_hours=fingerprints,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--september-control", action="store_true")
    args = cli.parse_args()
    print(
        json.dumps(
            september_control() if args.september_control else measure(), indent=2
        )
    )
