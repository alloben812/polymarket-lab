"""Compare five independent recordings through the two December 2 sports reconnects."""

from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import sqlite3

import zstandard

from latency.dated_records.recorder import entries
from latency.forward_paper.minute_io import read_minute
from latency.rewards.capture import records
from latency.rewards.quoter_store import unpack
from latency.run import DATA
from latency.sources.analyze import read_feed
from .first_fill import utc
from .gaps_1151 import wire_windows

WINDOWS = (
    (1796215532769377000, 1796215599630057000),
    (1796215614646129000, 1796215706767218000),
)
SPORT = ("01796215530003478000", "01796215599492579000", "01796215705610798000")
MINUTES = range(29936925, 29936929)
MS = 10**6


def report():
    hashes = {}

    def source(name):
        path = DATA / name
        hashes[name] = sha256(path.read_bytes()).hexdigest()
        return path

    sport, _ = wire_windows([source(f"postgame/segments/{s}.jsonl.zst") for s in SPORT])
    counts = [defaultdict(Counter) for _ in WINDOWS]

    def add(key, stamp, unit, n=1):
        for (left, right), bucket in zip(WINDOWS, counts, strict=True):
            if left < stamp + unit - 1 and stamp < right:
                row = bucket[key]
                row["possible"] += n
                row["by_stamp"] += n * (left < stamp)
                row["certain"] += n * (left < stamp and stamp + unit <= right)

    for (left, right), s in zip(WINDOWS, sport, strict=True):
        assert (s["last_wire"]["received"], s["first_data"]["received"]) == (
            utc(left),
            utc(right),
        )
    sealed_trades_ms = {}
    completed_book_slots_ms = {}
    for tick in MINUTES:
        slot = json.loads(source(f"rewards/slots/{tick}.json").read_bytes())
        assert slot["minute"] == tick
        completed_book_slots_ms[tick] = slot["finished_ms"]
        with read_minute(
            source(f"forward-paper/raw/{tick}.1796137803579.jsonl.zst")
        ) as raw:
            for line in raw:
                r = json.loads(line)
                key = r["type"]
                stamp = r["ts_ms"] * MS
                if key in {"binance", "second", "gap"}:
                    add("btc_" + key, stamp, MS)
                elif key == "market":
                    add("btc_market_frames", stamp, MS)
                    events = r["data"] if isinstance(r["data"], list) else [r["data"]]
                    prints = sum(
                        e.get("event_type") == "last_trade_price" for e in events
                    )
                    if prints:
                        add("btc_market_prints", stamp, MS, prints)
        with records(source(f"rewards/minutes/{tick}.jsonl.zst")) as raw:
            for r in raw:
                if r["type"] == "books":
                    add("reward_http_batches", r["received_ms"] * MS, MS)
                    add(
                        "reward_token_snapshots",
                        r["received_ms"] * MS,
                        MS,
                        len(r["books"]),
                    )
        with zstandard.open(source(f"rewards/trades/{tick}.json.zst"), "rt") as inp:
            trades = json.load(inp)
        assert trades["minute"] == tick and trades["complete"]
        sealed_trades_ms[tick] = trades["sealed_at_ms"]
        for tick_s, *_ in trades["rewarded_prints"]:
            add("reward_prints_by_exchange_second", tick_s * 10**9, 10**9)
    dated = source("dated-records/recorder/segments/01796215500016446000.jsonl.zst")
    for k, stamp, _, msg in entries(dated):
        if k == "frame" and msg:
            add("dated_market_frames", stamp, 1)
            prints = sum(event[0] == "t" for event in msg)
            if prints:
                add("dated_market_prints", stamp, 1, prints)
    feed = source("sources/1796215410384/book.jsonl.gz")
    for r in read_feed(feed):
        if r["t"] == "market":
            add("source_market_rows", r["ms"] * MS, MS)
            if r["e"]["event_type"] == "last_trade_price":
                add("source_market_prints", r["ms"] * MS, MS)
    decisions = []
    with closing(
        sqlite3.connect(
            (DATA / "postgame/paper.sqlite").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        rosters = [
            {
                r[0]
                for r in db.execute(
                    "SELECT DISTINCT cid FROM audit WHERE kind='gap' AND at_ns=?",
                    (left,),
                )
            }
            for left, _ in WINDOWS
        ]
    q = DATA / "rewards/quoter"
    for strategy, db_path in (
        ("A", q / "paper.sqlite"),
        ("B", q / "variants/B/paper.sqlite"),
        ("V", q / "variants/V/paper.sqlite"),
    ):
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
            rows = list(
                db.execute(
                    "SELECT minute,observed_ms,reason,payload FROM decisions WHERE observed_ms BETWEEN ? AND ? ORDER BY minute",
                    (WINDOWS[0][0] // MS, WINDOWS[-1][1] // MS),
                )
            )
        for tick, t, reason, payload in rows:
            if not any(left < t * MS < right for left, right in WINDOWS):
                continue
            d = unpack(payload)
            books = [r["book_ms"] for r in d["rows"]]
            selected_cids = {r["cid"] for r in d["rows"]}
            assert (
                reason == "sealed"
                and d["source_finished_ms"]
                == completed_book_slots_ms[d["source_minute"]]
                and d["source_finished_ms"] <= t < tick * 60000
                and max(books) <= d["source_finished_ms"]
            )
            decisions.append(
                dict(
                    strategy=strategy,
                    target_minute=tick,
                    decision_ms=t,
                    input_minute=d["source_minute"],
                    input_finished_ms=d["source_finished_ms"],
                    selected=len(books),
                    selected_also_in_sports_gaps=[
                        len(selected_cids & r) for r in rosters
                    ],
                    selected_books_min_max_ms=[min(books), max(books)],
                    selected_books_in_gap=[
                        sum(left < b * MS < right for b in books)
                        for left, right in WINDOWS
                    ],
                )
            )
    assert len(decisions) == 9
    return dict(
        sports=sport,
        counts=counts,
        sports_markets_at_two_gaps=[len(r) for r in rosters],
        c13_decisions=decisions,
        c13_trades_sealed_ms=sealed_trades_ms,
        c13_book_slots_completed_ms=completed_book_slots_ms,
        inputs_sha256=hashes,
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
