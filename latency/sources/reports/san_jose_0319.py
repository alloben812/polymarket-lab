"""Replay both market bindings of the December 3 San Jose–Houston scoreboard update."""

from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.sources.analyze import market_bindings, read_feed, top, update
from latency.sources.first_reaction import Tape

SEGMENT = "1796267469126"


@transfer_lock(DATA)
def report():
    root = DATA / "sources"
    folder = root / SEGMENT
    seal = json.loads((root / "reduced" / f"{SEGMENT}.json").read_bytes())
    required = ["manifest.json", "sports.jsonl.gz", "book.jsonl.gz"]
    hashes = {
        name: sha256((folder / name).read_bytes()).hexdigest() for name in required
    }
    assert hashes == {
        "manifest.json": seal["manifest_sha256"],
        **{n: seal["files"][n] for n in required[1:]},
    }
    markets = market_bindings(json.loads((folder / "manifest.json").read_bytes()))
    sports = list(read_feed(folder / "sports.jsonl.gz"))
    facts = [r["f"] for r in sports if r["t"] == "fact"]
    assert len(facts) == 2 and {f["key"] for f in facts} == {"90123943/(1, 0)/False"}
    (previous,) = {f["previous_ms"] for f in facts}
    (received,) = {f["received_ms"] for f in facts}
    arrival = received + 1250
    assert received - previous == 65056 and all(f["source_ms"] is None for f in facts)
    tokens = {
        tok
        for f in facts
        for tok in markets[f["condition_id"], f["source"]]["tokens"].values()
    }
    encoded = [t.encode() for t in tokens]
    quotes, prints = defaultdict(list), defaultdict(list)
    depth = {}
    tape = Tape(tokens)
    boundaries = []
    event_counts = Counter()
    with gzip.open(folder / "book.jsonl.gz", "rb") as stream:
        for line in stream:
            if (
                not any(t in line for t in encoded)
                and b'"segment"' not in line
                and b'"gap"' not in line
            ):
                continue
            row = json.loads(line)
            tape.accept(row)
            ts = row["ms"]
            if row["t"] in ("segment", "gap"):
                boundaries.append((row["t"], ts, row.get("uncertain_since")))
                depth.clear()
                for tok in tokens:
                    quotes[tok].append((ts, None, None))
                continue
            event = row.get("e", {})
            tok, kind = event.get("asset_id"), event.get("event_type")
            if tok not in tokens:
                continue
            event_counts[tok, kind] += 1
            if kind == "last_trade_price":
                prints[tok].append((ts, event["side"], event["price"], event["size"]))
            if kind not in ("book", "price_change", "best_bid_ask"):
                continue
            if kind == "book":
                depth[tok] = {"bid": {}, "ask": {}}
            if tok in depth and kind != "best_bid_ask":
                update(depth[tok], event)
            bbo = tape.previous.get(tok)
            sizes = None
            if (
                bbo
                and None not in bbo
                and tok in tape.books
                and tok in depth
                and top(depth[tok]) == bbo
            ):
                sizes = tuple(depth[tok][s][p] for s, p in zip(("bid", "ask"), bbo))
            state = (ts, bbo, sizes)
            if not quotes[tok] or quotes[tok][-1][1:] != state[1:]:
                quotes[tok].append(state)
    outcome = {}
    for fact in facts:
        cid, token, side = fact["condition_id"], fact["token"], fact["outcome"]
        market = markets[cid, fact["source"]]
        assert market["tokens"][side] == token and market["delay_s"] == 1
        (result,) = [f for f in seal["facts"] if f["condition_id"] == cid]
        assert (
            result["paper"] is None
            and result["quality"] == "source_clock_missing_or_outside_60s"
        )
        assert all(
            result["first_reaction"][k]["quality"] == "source_interval_exceeds_60s"
            for k in ("quote", "trade")
        )
        history = quotes[token]
        snapshots = {
            label: next((r for r in reversed(history) if r[0] <= at), None)
            for label, at in (
                ("previous", previous),
                ("receipt", received),
                ("arrival", arrival),
            )
        }
        previous_ask = snapshots["previous"][1][1]
        snapshots["first_higher_ask_between_readings"] = next(
            (
                r
                for r in history
                if previous < r[0] <= received
                and r[1]
                and r[1][1] is not None
                and r[1][1] > previous_ask
            ),
            None,
        )
        snapshots["first_lost_depth_after_previous"] = next(
            (r for r in history if previous < r[0] <= received and r[2] is None), None
        )
        snapshots["first_lost_depth_after_receipt"] = next(
            (r for r in history if r[0] > received and r[2] is None), None
        )
        snapshots["first_price_change_after_receipt"] = next(
            (r for r in history if r[0] > received and r[1] != snapshots["receipt"][1]),
            None,
        )
        snapshots["first_depth_change_after_receipt"] = next(
            (r for r in history if r[0] > received), None
        )
        nearby = {}
        for label, tok in market["tokens"].items():
            recent = prints[tok]
            nearby[label] = dict(
                before=next((p for p in reversed(recent) if p[0] <= previous), None),
                between=[p for p in recent if previous < p[0] <= received],
                after=next((p for p in recent if p[0] > received), None),
                rows={
                    kind: cnt for (key, kind), cnt in event_counts.items() if key == tok
                },
            )
        outcome[market["slug"]] = dict(
            side=side,
            snapshots=snapshots,
            prints=nearby,
            baselines={
                k: result[k]
                for k in ("previous_reading_diagnostic", "receipt_baseline_diagnostic")
            },
        )
    return dict(
        start=seal["start"],
        end=seal["end"],
        hashes=hashes,
        previous=previous,
        received=received,
        arrival=arrival,
        source_rows=Counter(r["t"] for r in sports),
        book_boundaries=boundaries,
        reaction_counts=seal["first_reaction_counts"],
        markets=outcome,
    )


if __name__ == "__main__":
    print(json.dumps(report(), default=str, sort_keys=True, indent=2))
