"""Reproduce direct football book and trade diagnostics for the December 3 STL score."""

from collections import defaultdict
from hashlib import sha256
import gzip
import io
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import top, update
from latency.sources.first_reaction import Tape

SEGMENT = "1796266200263"


@transfer_lock(DATA)
def report():
    root = DATA / "sources"
    folder = root / SEGMENT
    seal = json.loads((root / "reduced" / (SEGMENT + ".json")).read_bytes())
    data = {
        n: (folder / n).read_bytes()
        for n in ("manifest.json", "book.jsonl.gz", "sports.jsonl.gz")
    }
    hashes = {k: sha256(blob).hexdigest() for k, blob in data.items()}
    assert all(
        h == (seal["manifest_sha256"] if n == "manifest.json" else seal["files"][n])
        for n, h in hashes.items()
    )
    sports = [
        json.loads(line)
        for line in gzip.decompress(data["sports.jsonl.gz"]).splitlines()
    ]
    facts = [r["f"] for r in sports if r["t"] == "fact"]
    assert len(facts) == 2 and {f["key"] for f in facts} == {"90123947/(1, 0)/False"}
    (base,) = {f["previous_ms"] for f in facts}
    (receipt,) = {f["received_ms"] for f in facts}
    binds = {m["condition_id"]: m for m in json.loads(data["manifest.json"])["markets"]}
    selected = {f["condition_id"]: binds[f["condition_id"]] for f in facts}
    assert len(selected) == 2 and all(
        f["source_ms"] is None and not f["independent"] for f in facts
    )
    tokens = {t for m in selected.values() for t in m["tokens"].values()}
    keys = [t.encode() for t in tokens]
    tape = Tape(tokens)
    books, history, trades = {}, defaultdict(list), defaultdict(list)
    boundaries = []
    with gzip.GzipFile(fileobj=io.BytesIO(data["book.jsonl.gz"])) as stream:
        for line in stream:
            if (
                not any(k in line for k in keys)
                and b'"segment"' not in line
                and b'"gap"' not in line
            ):
                continue
            row = json.loads(line)
            t = row["ms"]
            tape.accept(row)
            if row["t"] in ("gap", "segment"):
                boundaries.append([row["t"], t, row.get("uncertain_since")])
                books.clear()
                for token in tokens:
                    history[token].append((t, None, None))
                continue
            e = row.get("e", {})
            tok = e.get("asset_id")
            if tok not in tokens:
                continue
            kind = e["event_type"]
            if kind == "last_trade_price":
                trades[tok].append([t, e["side"], e["price"], e["size"]])
            if kind not in ("book", "price_change", "best_bid_ask"):
                continue
            if kind == "book":
                books[tok] = {"bid": {}, "ask": {}}
            if kind != "best_bid_ask" and tok in books:
                update(books[tok], e)
            quote = tape.previous.get(tok)
            sizes = None
            if (
                quote
                and None not in quote
                and tok in tape.books
                and tok in books
                and top(books[tok]) == quote
            ):
                sizes = tuple(
                    books[tok][side][p] for side, p in zip(("bid", "ask"), quote)
                )
            state = (t, quote, sizes)
            if not history[tok] or history[tok][-1][1:] != state[1:]:
                history[tok].append(state)
    results = {}
    for fact in facts:
        market = selected[fact["condition_id"]]
        side, token = fact["outcome"], fact["token"]
        assert market["tokens"][side] == token and market["delay_s"] == 1
        anchor = receipt + 1250
        states = history[token]

        def asof(ms):
            return next((r for r in reversed(states) if r[0] <= ms), None)

        current = next(
            f for f in seal["facts"] if f["condition_id"] == fact["condition_id"]
        )
        assert (
            current["quality"] == "source_clock_missing_or_outside_60s"
            and current["paper"] is None
        )
        assert {
            current["first_reaction"][k]["quality"] for k in ("quote", "trade")
        } == {"capture_clock_reversal"}
        nearby = {}
        for s, tok in market["tokens"].items():
            pts = trades[tok]
            nearby[s] = {
                "last_before_previous_reading": next(
                    (r for r in reversed(pts) if r[0] <= base), None
                ),
                "between_readings": [r for r in pts if base < r[0] <= receipt],
                "first_after_reading": next((r for r in pts if r[0] > receipt), None),
            }
        interval = [asof(base), *(r for r in states if base < r[0] <= receipt)]
        asks = [r[1][1] for r in interval if r and r[1] and r[1][1] is not None]
        results[market["slug"]] = dict(
            observed_ask_range_between_readings=[min(asks), max(asks)],
            side=side,
            previous=asof(base),
            receipt=asof(receipt),
            arrival=asof(anchor),
            last_verified_at_or_before_receipt=next(
                (r for r in reversed(states) if r[0] <= receipt and r[2]), None
            ),
            first_verified_after_arrival=next(
                (r for r in states if r[0] > anchor and r[2]), None
            ),
            nearby_prints=nearby,
            source_quality=current["quality"],
            first_reaction=current["first_reaction"]["trade"]["quality"],
        )
    return dict(
        seal_sha256=hashes,
        previous_ms=base,
        received_ms=receipt,
        sports_events=[
            {
                k: r.get(k)
                for k in ("t", "ms", "uncertain_since", "gap_since", "reason")
                if k in r
            }
            for r in sports
            if r["t"] != "fact"
        ],
        market_boundaries=boundaries,
        selected_token_clock_reversal=tape.clock_reversal,
        markets=results,
    )


if __name__ == "__main__":
    print(json.dumps(report(), default=str, sort_keys=True, indent=2))
