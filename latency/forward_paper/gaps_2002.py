"""Replay the two BTC market reconnects and the following sports outage on 2 December.

Run from the checkout with latency/.venv/bin/python -m latency.forward_paper.gaps_2002.
All intervals use receipt time at the Mac. The sports boundary milliseconds are excluded.
"""

from collections import Counter
from contextlib import closing
from hashlib import file_digest
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.gaps_1151 import wire_windows
from latency.run import DATA
from latency.sources.analyze import read_feed
from .minute_io import read_minute

SPORT_LAST = 1796241745781392000
SPORT_FILES = ("01796241720051433000.jsonl.zst", "01796241836753693000.jsonl.zst")
SOURCE_SEGMENT = "1796241311308"


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def interval(left, right, markets, trades, seconds, c5):
    market_ms = [ms for ms in markets if left < ms < right]
    ids = [ident for at, ident, _ in trades if left < at < right]
    candles = [r for r in seconds if left < r["ts_ms"] < right]
    carried = {r["s"]: r["t_d"] for r in candles if r["carried"]}
    matches = [
        (exchange // 1000, received - carried[exchange // 1000])
        for received, _, exchange in trades
        if exchange // 1000 in carried
    ]
    c5_market = [ms for ms, typ, _ in c5 if typ == "market" and left < ms < right]
    c5_types = Counter(
        kind for ms, typ, kind in c5 if left < ms < right and typ == "market"
    )
    other = Counter(typ for ms, typ, _ in c5 if left < ms < right and typ != "market")
    return dict(
        receipt_endpoints_ms=[left, right],
        btc_market_messages=len(market_ms),
        maximum_btc_market_spacing_ms=max(
            (b - a for a, b in zip(market_ms, market_ms[1:])), default=None
        ),
        binance_trades=len(ids),
        binance_ids=[ids[0], ids[-1]],
        consecutive=all(b == a + 1 for a, b in zip(ids, ids[1:])),
        seconds_emitted=len(candles),
        carried_seconds=sorted(carried),
        traded_carried_seconds=len({sec for sec, _ in matches}),
        trades_with_carried_exchange_second=len(matches),
        trades_received_after_emission=sum(lag > 0 for _, lag in matches),
        trades_same_emission_millisecond=sum(lag == 0 for _, lag in matches),
        receipt_minus_emission_ms=[
            min(lag for _, lag in matches),
            max(lag for _, lag in matches),
        ]
        if matches
        else None,
        c5_market_messages=len(c5_market),
        c5_market_types=c5_types,
        c5_other=other,
        c5_maximum_spacing_ms=max(
            (b - a for a, b in zip(c5_market, c5_market[1:])), default=None
        ),
    )


def report():
    files, rows, trades, seconds, controls, first, c5 = {}, [], [], [], [], {}, []
    opened = None
    src = DATA / "sources" / SOURCE_SEGMENT / "book.jsonl.gz"
    with transfer_lock(DATA):
        for minute in range(29937359, 29937364):
            (path,) = (DATA / "forward-paper/raw").glob(f"{minute}.*.jsonl.zst")
            files[path.name] = digest(path)
            with read_minute(path) as stream:
                for line in stream:
                    r = json.loads(line)
                    typ, ms = r["type"], r["ts_ms"]
                    if typ == "market":
                        rows.append(ms)
                        if opened is not None:
                            books = r["data"]
                            assert all(
                                b["event_type"] == "book"
                                and "bids" in b
                                and "asks" in b
                                for b in books
                            )
                            first[opened] = [ms, len({b["asset_id"] for b in books})]
                            opened = None
                    elif typ == "binance":
                        trades.append((ms, r["data"]["t"], r["data"]["T"]))
                    elif typ == "second":
                        seconds.append(r)
                    elif typ in {"gap", "disconnect"}:
                        assert r["feed"] == "market"
                        controls.append(r)
                        if typ == "gap":
                            opened = r["end_ms"]
        paths = [DATA / "postgame/segments" / n for n in SPORT_FILES]
        for p in paths:
            files[p.name] = digest(p)
        (sport,), end = wire_windows(paths, expected_windows=1)
        files[str(src.relative_to(DATA))] = digest(src)
        reduced = json.loads(
            (DATA / "sources/reduced" / (SOURCE_SEGMENT + ".json")).read_bytes()
        )
        assert files[str(src.relative_to(DATA))] == reduced["files"][src.name]
        for r in read_feed(src):
            if 1796241545000 <= r["ms"] <= end // 10**6:
                c5.append((r["ms"], r["t"], r.get("e", {}).get("event_type")))
    assert [c["type"] for c in controls] == ["disconnect", "gap"] * 2
    result = []
    for down, gap in zip(controls[::2], controls[1::2]):
        left = down["since_ms"]
        connected = gap["end_ms"]
        right, depth = first[connected]
        assert (
            left == gap["start_ms"]
            and left in rows
            and right == min(ms for ms in rows if ms > left)
        )
        result.append(
            dict(
                detected_ms=down["ts_ms"],
                reason=down["reason"],
                connected_ms=connected,
                frame_gap_ms=right - left,
                distinct_full_books=depth,
                measurements=interval(left, right, rows, trades, seconds, c5),
            )
        )
    assert sport["last_wire"]["received"] == "2026-12-02T20:02:25.781392000Z"
    official = interval(SPORT_LAST // 10**6, end // 10**6, rows, trades, seconds, c5)
    with closing(
        sqlite3.connect(
            (DATA / "forward-paper/decisions.sqlite").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        paper = db.execute(
            "SELECT count(*) FROM paper_records WHERE td>=? AND td<?",
            (29937359 * 60000, 29937364 * 60000),
        ).fetchone()[0]
    return dict(
        files=files,
        btc_gaps=result,
        sports_window=sport,
        sports_measurements=official,
        sport_btc_control_count=sum(
            SPORT_LAST < c["ts_ms"] * 10**6 < end for c in controls
        ),
        paper_records_1959_to_2004=paper,
    )


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
