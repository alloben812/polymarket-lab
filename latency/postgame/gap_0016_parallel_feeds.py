"""Compare the closed 00:16 sports gap with two other public feeds on the Mac."""

from collections import Counter
from contextlib import closing
from hashlib import file_digest
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.forward_paper.minute_io import read_minute
from latency.run import DATA
from latency.sources.analyze import read_feed

START_NS = 1796257006085465000
END_NS = 1796257115860818000
FIRST_MS = (START_NS + 999_999) // 1_000_000
STOP_MS = END_NS // 1_000_000
SEGMENT = "1796256695539"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def btc():
    streams = {"market": [], "binance": []}
    trade_ids, notices, hashes = [], [], {}
    for minute in range(FIRST_MS // 60_000, (STOP_MS - 1) // 60_000 + 1):
        (path,) = (DATA / "forward-paper/raw").glob(f"{minute}.*.jsonl.zst")
        hashes[path.name] = digest(path)
        with read_minute(path) as stream:
            for line in stream:
                row = json.loads(line)
                at, kind = row["ts_ms"], row["type"]
                if not FIRST_MS <= at < STOP_MS:
                    continue
                if kind in streams:
                    streams[kind].append(at)
                if kind == "binance":
                    trade_ids.append(row["data"]["t"])
                if kind in ("connect", "disconnect", "gap"):
                    notices.append((at, kind))
    result = {}
    for name, stamps in streams.items():
        stamps.sort()
        result[name] = dict(
            count=len(stamps),
            first_ms=stamps[0],
            last_ms=stamps[-1],
            max_inside_pause_ms=max(b - a for a, b in zip(stamps, stamps[1:])),
        )
    result.update(
        trade_id_min=min(trade_ids),
        trade_id_max=max(trade_ids),
        trade_ids_unique=len(set(trade_ids)),
        notices=notices,
        sha256=hashes,
    )
    return result


def sports():
    folder = DATA / "sources" / SEGMENT
    raw = folder / "book.jsonl.gz"
    sealed = json.loads((DATA / "sources/reduced" / f"{SEGMENT}.json").read_text())
    assert digest(raw) == sealed["files"][raw.name]
    manifest = folder / "manifest.json"
    assert digest(manifest) == sealed["manifest_sha256"]
    with closing(
        sqlite3.connect(
            (DATA / "postgame/paper.sqlite").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        lost = dict(
            db.execute(
                "SELECT cid,count(*) FROM audit WHERE kind=? AND at_ns=? GROUP BY cid",
                ("censored", START_NS),
            )
        )
    markets = [
        r
        for r in json.loads(manifest.read_bytes())["markets"]
        if r["condition_id"] in lost
    ]
    tokens = {}
    for market in markets:
        for side, token in market["tokens"].items():
            tokens[token] = dict(
                slug=market["slug"],
                side=side,
                last_before=None,
                first_after=None,
                types=Counter(),
                first_inside=None,
                last_inside=None,
                trades=[],
            )
    notices, totals = [], Counter()
    first, last = None, None
    for row in read_feed(raw):
        ms, kind = row["ms"], row["t"]
        if kind in ("gap", "segment"):
            notices.append([kind, ms])
        if kind != "market":
            continue
        e = row["e"]
        inside = FIRST_MS <= ms < STOP_MS
        if inside:
            totals[e["event_type"]] += 1
            first = ms if first is None else min(ms, first)
            last = ms if last is None else max(ms, last)
        t = tokens.get(e["asset_id"])
        if t is None:
            continue
        if ms < FIRST_MS:
            t["last_before"] = ms
        elif ms >= STOP_MS:
            if t["first_after"] is None:
                t["first_after"] = ms
        else:
            t["types"][e["event_type"]] += 1
            t["first_inside"] = (
                ms if t["first_inside"] is None else min(ms, t["first_inside"])
            )
            t["last_inside"] = (
                ms if t["last_inside"] is None else max(ms, t["last_inside"])
            )
            if e["event_type"] == "last_trade_price":
                t["trades"].append(
                    {k: e.get(k) for k in ("side", "price", "size", "timestamp")}
                )
    return dict(
        censored_markets=len(lost),
        censored_orders=sum(lost.values()),
        selected={r["slug"]: lost[r["condition_id"]] for r in markets},
        tokens=list(tokens.values()),
        in_gap_events=totals,
        first_ms=first,
        last_ms=last,
        source_markers=notices,
        manifest_sha256=sealed["manifest_sha256"],
        book_sha256=sealed["files"][raw.name],
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        result = dict(sports=sports(), btc=btc())
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
