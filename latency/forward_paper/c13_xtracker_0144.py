"""Compare sealed December 3 BTC receipts, XTracker polls and scheduled C13 decisions."""

from collections import Counter
from hashlib import sha256
import gzip
import json
import sqlite3
import zlib

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .minute_io import read_minute


START = 29937704  # 01:44 UTC
STOP = START + 3


def xtracker(stamp):
    source = DATA / "sources"
    name = "xtracker.jsonl.gz"
    raw = (source / str(stamp) / name).read_bytes()
    digest = sha256(raw).hexdigest()
    seal = json.loads((source / "reduced" / f"{stamp}.json").read_bytes())
    assert digest == seal["files"][name]
    rows = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
    (index,) = [i for i, r in enumerate(rows) if r["t"] == "gap"]
    gap = rows[index]
    assert gap["network_timeout"] and gap["recovery"] == "single_retry_if_time"
    periods = {}
    for key in sorted({r["event"] for r in rows if r["t"] == "source_poll"}):
        before = next(r for r in reversed(rows[:index]) if r.get("event") == key)
        after = next(r for r in rows[index + 1 :] if r.get("event") == key)
        assert after["baseline_after_gap"] and not any(
            r["counter_complete"] for r in (before, after)
        )
        periods[key] = [before["ms"], after["ms"], before["total"], after["total"]]
    return dict(sha256=digest, gap=gap, bounds_and_counts=periods)


def decisions():
    result = {}
    root = DATA / "rewards/quoter"
    for variant, folder in (
        ("A", root),
        ("B", root / "variants/B"),
        ("V", root / "variants/V"),
    ):
        db = sqlite3.connect((folder / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
        try:
            result[variant] = []
            for minute, ms, reason, blob in db.execute(
                "SELECT minute,observed_ms,reason,payload FROM decisions WHERE minute BETWEEN ? AND ? ORDER BY minute",
                (START - 1, STOP),
            ):
                assert reason == "sealed"
                row = json.loads(zlib.decompress(blob))
                result[variant].append(
                    [minute, ms, row["source_minute"], len(row["rows"])]
                )
        finally:
            db.close()
        assert len(result[variant]) == 5
    return result


def bounds(rows):
    return [rows[0]["ts_ms"], rows[-1]["ts_ms"]]


def longest(rows):
    return max(
        (b["ts_ms"] - a["ts_ms"], a["ts_ms"], b["ts_ms"])
        for a, b in zip(rows, rows[1:])
    )


def report():
    rows, digests = [], {}
    with transfer_lock(DATA):
        for minute in (*range(START - 1, STOP + 1), START + 5):
            (file,) = (DATA / "forward-paper/raw").glob(f"{minute}.*.jsonl.zst")
            digests[file.name] = sha256(file.read_bytes()).hexdigest()
            with read_minute(file) as stream:
                rows.extend(map(json.loads, stream))
        sources = [xtracker(stamp) for stamp in (1796261767431, 1796262407178)]
    window = [r for r in rows if START <= r["ts_ms"] // 60000 < STOP]
    bins = [r for r in window if r["type"] == "binance"]
    markets = [r for r in window if r["type"] == "market"]
    seconds = [r for r in window if r["type"] == "second"]
    carried = {r["s"]: r["t_d"] for r in seconds if r["carried"]}
    trades = [r for r in rows if r["type"] == "binance"]
    matches = [
        (r["ts_ms"] - carried[s], s)
        for r in trades
        if (s := r["data"]["T"] // 1000) in carried
    ]
    first, last = bins[0]["data"]["t"], bins[-1]["data"]["t"]
    assert all(r["data"]["t"] == first + i for i, r in enumerate(bins))
    lag = sorted(r["ts_ms"] - r["data"]["T"] for r in bins)
    pauses = []
    for source in sources:
        ms = source["gap"]["ms"]
        prev = next(r for r in reversed(trades) if r["ts_ms"] < ms)
        follow = next(r for r in trades if r["ts_ms"] >= ms)
        pauses.append(
            dict(
                marker_ms=ms,
                btc_ms=bounds([prev, follow]),
                btc_ids=[r["data"]["t"] for r in (prev, follow)],
                resumed_exchange_ms=follow["data"]["T"],
                market_inside=sum(
                    r["type"] == "market"
                    and prev["ts_ms"] < r["ts_ms"] < follow["ts_ms"]
                    for r in rows
                ),
            )
        )
    by_minute = []
    for minute in range(START, STOP):
        items = [r for r in window if r["ts_ms"] // 60000 == minute]
        by_minute.append(
            [
                minute,
                Counter(r["type"] for r in items),
                sum(bool(r.get("carried")) for r in items),
            ]
        )
    return dict(
        files=digests,
        xtracker=sources,
        c13=decisions(),
        minutes=by_minute,
        btc_ids=[first, last],
        btc_receipt_bounds=bounds(bins),
        btc_longest_pause=longest(bins),
        market_bounds=bounds(markets),
        market_longest_pause=longest(markets),
        observed_receipt_minus_exchange_ms=[lag[0], lag[len(lag) // 2], lag[-1]],
        over_one_second=sum(n > 1000 for n in lag),
        markers=pauses,
        carried=dict(
            emitted=len(seconds),
            repeated=len(carried),
            with_trades=len({s for _, s in matches}),
            trades=len(matches),
            after_emission=sum(d > 0 for d, _ in matches),
            max_after_emission_ms=max(d for d, _ in matches),
        ),
        clock_errors=[r for r in window if r["type"] == "clock_error"],
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
