"""Reproduce the first London 11°C crossing from three sealed public local segments."""

from collections import Counter
from datetime import datetime
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from zoneinfo import ZoneInfo

from latency.sources.first_reaction import Tape
from latency.sources.reports.beijing_8c_check import ROOT, utc

CHUNKS = ("1796100064243", "1796100703914", "1796101332814")
SLUG = "highest-temperature-in-london-on-december-1-2026-11c"


def records(path):
    with gzip.open(path, "rt") as source:
        for line in source:
            yield json.loads(line)


def inspect(chunk):
    folder = ROOT / chunk
    reduced = json.loads((ROOT / "reduced" / (chunk + ".json")).read_bytes())
    seals = {"manifest.json": reduced["manifest_sha256"]}
    for name in ("metar.jsonl.gz", "book.jsonl.gz"):
        seals[name] = reduced["files"][name]
    for name, expected in seals.items():
        with (folder / name).open("rb") as raw:
            h = sha256()
            for block in iter(lambda: raw.read(1024 * 1024), b""):
                h.update(block)
            if h.hexdigest() != expected:
                raise ValueError(f"{chunk}/{name} differs from its sealed reduction")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    (market,) = [m for m in manifest["markets"] if m["slug"] == SLUG]
    if sha256(market["rules"].encode()).hexdigest() != market["rules_sha256"]:
        raise ValueError("market rules differ")
    tokens = {t: side for side, t in market["tokens"].items()}
    tape = Tape(tokens)
    prints, snapshots, gaps = [], [], []
    counts = {side: Counter() for side in tokens.values()}
    for row in records(folder / "book.jsonl.gz"):
        tape.accept(row)
        if row["t"] in ("segment", "gap"):
            gaps.append([utc(row["ms"]), row["t"]])
        event = row.get("e", {})
        side = tokens.get(event.get("asset_id"))
        if not side:
            continue
        kind = event["event_type"]
        counts[side][kind] += 1
        if kind == "last_trade_price":
            prints.append(
                [row["ms"], side, event["side"], event["price"], event["size"]]
            )
        if kind == "book":
            depths = {}
            for key, best in (("bids", max), ("asks", min)):
                levels = [
                    (Decimal(v["price"]), Decimal(v["size"]))
                    for v in event[key]
                    if Decimal(v["size"]) > 0
                ]
                depths[key] = (
                    None if not levels else list(best(levels, key=lambda v: v[0]))
                )
            snapshots.append([row["ms"], side, depths])
    if tape.clock_reversal:
        raise ValueError("local book receive time went backwards")
    facts = [
        row["f"]
        for row in records(folder / "metar.jsonl.gz")
        if row["t"] == "fact" and row["f"]["condition_id"] == market["condition_id"]
    ]
    derived = [
        f for f in reduced["facts"] if f["condition_id"] == market["condition_id"]
    ]
    if len(facts) != len(derived) or any(
        any(d.get(key) != value for key, value in f.items())
        for f, d in zip(facts, derived)
    ):
        raise ValueError("raw and reduced weather facts differ")
    quotes = {
        side: [
            (at, kind, top)
            for at, kind, top in tape.rows[t]
            if kind in ("quote", "gap")
        ]
        for t, side in tokens.items()
    }
    summary = dict(
        seals=seals,
        events=counts,
        segments_and_gaps=gaps,
        last_confirmed=utc(tape.confirmed),
        prints=[[utc(at), *body] for at, *body in prints],
    )
    for side, events in quotes.items():
        observed = [(utc(at), top) for at, kind, top in events if kind == "quote"]
        summary[side] = (
            {"first_bbo": observed[0], "last_bbo": observed[-1]} if observed else {}
        )
    return market, derived, quotes, prints, snapshots, summary


def anchor(receipt, at):
    _, _, books, prints, snapshots, _ = receipt
    result = dict(at=utc(at), sides={})
    for side, events in books.items():
        last = next((r for r in reversed(events) if r[0] <= at), None)
        first = next((r for r in events if at < r[0]), None)
        snap = next(
            (s for s in reversed(snapshots) if s[1] == side and s[0] <= at), None
        )

        def quote(r):
            return None if not r else dict(received=utc(r[0]), kind=r[1], bid_ask=r[2])

        result["sides"][side] = dict(
            last_state=quote(last),
            next_event=quote(first),
            last_full_snapshot=[utc(snap[0]), snap[2]] if snap else None,
        )
    result["prints_next_60s"] = [
        [utc(t), *rest] for t, *rest in prints if at < t <= at + 60_000
    ]
    return result


def main():
    chunks = [inspect(c) for c in CHUNKS]
    market = chunks[1][0]
    for other, *_ in chunks:
        for key in (
            "condition_id",
            "tokens",
            "rules_sha256",
            "local_day",
            "zone",
            "station",
            "threshold",
            "op",
        ):
            if market[key] != other[key]:
                raise ValueError("market or binding changed between segments")
    (fact,) = chunks[1][1]
    if fact["outcome"] != "No" or fact["token"] != market["tokens"]["No"]:
        raise ValueError("source outcome differs from the bound market")
    nominal, previous, received = (
        fact[k] for k in ("source_ms", "previous_ms", "received_ms")
    )
    local = datetime.fromtimestamp(nominal / 1000, ZoneInfo(market["zone"]))
    if str(local.date()) != market["local_day"] or not nominal < previous < received:
        raise ValueError("station date or clocks differ from the recorded crossing")
    return dict(
        slug=SLUG,
        market={
            k: market.get(k)
            for k in (
                "condition_id",
                "tokens",
                "rules_sha256",
                "station",
                "local_day",
                "zone",
                "threshold",
                "op",
                "delay_s",
                "end_ms",
                "fee_rate",
            )
        },
        station_local_time=local.isoformat(),
        reported_high=fact["source_value"],
        prior_high=fact["prior_daily_high"],
        interval_ms=received - previous,
        elapsed_since_station_ms=received - nominal,
        first_reaction=fact["first_reaction"],
        diagnostics=fact["receipt_baseline_diagnostic"],
        station=anchor(chunks[0], nominal),
        previous_station_read=anchor(chunks[1], previous),
        received=anchor(chunks[1], received),
        chunks={c: r[-1] for c, r in zip(CHUNKS, chunks)},
    )


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2, default=str))
