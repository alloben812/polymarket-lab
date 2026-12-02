"""Replay sealed football scoreboard receipts and their bound markets."""

from hashlib import sha256
import argparse
import gzip
import io
import json

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.sources.analyze import top, update
from latency.sources.first_reaction import Tape, observe
from latency.sources.reports.recorder_recovery_check import ROOT

SCORES = {
    "1796239371949": {1796239856965: "(0, 3)"},
    "1796240000654": {1796240187311: "(0, 4)", 1796240430637: "(1, 0)"},
    "1796241311308": {1796241571163: "(1, 0)", 1796241865871: "(1, 1)"},
    "1796241977388": {1796242320772: "(2, 0)", 1796242443035: "(0, 1)"},
    "1796242630522": {1796242985814: "(0, 1)", 1796243195866: "(1, 1)"},
}


def measure(*, following=False, manchester=False, segment="1796239371949"):
    if manchester:
        segment = "1796241311308"
    elif following:
        segment = "1796240000654"
    scores = SCORES[segment]
    folder = ROOT / segment
    reduced = json.loads((ROOT / "reduced" / (segment + ".json")).read_bytes())
    names = ("manifest.json", "book.jsonl.gz", "sports.jsonl.gz", "metar.jsonl.gz")
    with transfer_lock(DATA):
        raw = {name: (folder / name).read_bytes() for name in names}
    hashes = {name: sha256(blob).hexdigest() for name, blob in raw.items()}
    assert hashes["manifest.json"] == reduced["manifest_sha256"]
    assert all(hashes[name] == reduced["files"][name] for name in names[1:])

    markets = {
        m["condition_id"]: m for m in json.loads(raw["manifest.json"])["markets"]
    }
    facts = [
        r["f"]
        for line in gzip.decompress(raw["sports.jsonl.gz"]).splitlines()
        if (r := json.loads(line))["t"] == "fact" and r["ms"] in scores
    ]
    for received in scores:
        pair = [f for f in facts if f["received_ms"] == received]
        assert len(pair) == 2 and len({f["condition_id"] for f in pair}) == 2
    tokens = {t for f in facts for t in markets[f["condition_id"]]["tokens"].values()}
    tape, books, states, prints, markers = Tape(tokens), {}, {}, {}, []
    first_market = None
    for token in tokens:
        states[token] = []
    with gzip.GzipFile(fileobj=io.BytesIO(raw["book.jsonl.gz"])) as source:
        for line in source:
            r = json.loads(line)
            t = r["ms"]
            tape.accept(r)
            if r["t"] == "market" and first_market is None:
                first_market = t
            if r["t"] in ("segment", "gap"):
                markers.append([r["t"], t])
                books.clear()
            event = r.get("e", {})
            token = event.get("asset_id")
            if token not in tokens:
                continue
            kind = event["event_type"]
            if kind == "last_trade_price":
                prints.setdefault((token, t), []).append(
                    [event[k] for k in ("side", "price", "size")]
                )
            if kind == "book":
                books[token] = {"bid": {}, "ask": {}}
            if kind in ("best_bid_ask", "price_change", "book"):
                if kind != "best_bid_ask" and token in books:
                    update(books[token], event)
                bbo = tape.previous.get(token)
                depth = None
                if (
                    bbo
                    and token in tape.books
                    and token in books
                    and top(books[token]) == bbo
                ):
                    depth = [
                        books[token][k].get(p) for k, p in zip(("bid", "ask"), bbo)
                    ]
                snapshot = [bbo, depth]
                if not states[token] or states[token][-1][1] != snapshot:
                    states[token].append((t, snapshot))
    # These cases include a failed first connection. Every scored book and trade
    # must come from a recording that is continuous after its first market frame.
    assert not tape.clock_reversal and first_market is not None
    assert markers and all(t <= first_market for _, t in markers)
    assert first_market <= min(f["received_ms"] for f in facts)
    result = []
    for fact in facts:
        received = fact["received_ms"]
        cid, token = fact["condition_id"], fact["token"]
        m = markets[cid]
        assert m["tokens"][fact["outcome"]] == token and m["source"] == fact["source"]
        assert (
            fact["key"].endswith("/" + scores[received] + "/False")
            and not fact["independent"]
            and fact["source_ms"] is None
        )
        (saved,) = [
            a
            for a in reduced["facts"]
            if a["condition_id"] == cid and a["received_ms"] == received
        ]
        measured = observe(m, fact, tape, reduced["end"] + 1, reduced["end"])
        assert measured == saved["first_reaction"]
        print_time = measured["trade"]["received_ms"]
        trade = None
        if print_time is not None:
            trade_token = token
            if measured["trade"]["leg"] == "mirror":
                (trade_token,) = set(m["tokens"].values()) - {token}
            trade = prints[trade_token, print_time]
        timeline = states[token]
        arrival = received + int(m["delay_s"] * 1000) + 250
        assert arrival <= tape.confirmed
        result.append(
            dict(
                market=m["slug"],
                side=fact["outcome"],
                previous_source_ms=fact["previous_ms"],
                source_received_ms=received,
                reaction=measured,
                trade=trade,
                top_and_size={
                    k: next(row for t, row in reversed(timeline) if t <= mark)
                    for k, mark in (("receipt", received), ("arrival", arrival))
                },
                receipt_diagnostic=saved["receipt_baseline_diagnostic"]["quality"],
                paper=saved["paper"],
            )
        )
    weather = [
        json.loads(line) for line in gzip.decompress(raw["metar.jsonl.gz"]).splitlines()
    ]
    gaps = [i for i, r in enumerate(weather) if r["t"] == "gap"]
    return dict(
        hashes=hashes,
        markers=markers,
        markets=result,
        first_reaction_counts=reduced["first_reaction_counts"],
        metar_before_gap_next=[
            [r["t"], r["ms"], r.get("reason")]
            for r in weather[max(0, min(gaps) - 1) : max(gaps) + 2]
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument(
        "--following", action="store_true", help="check the 19:33–19:43 UTC segment"
    )
    cases.add_argument(
        "--manchester", action="store_true", help="check the 19:55–20:05 UTC segment"
    )
    cases.add_argument(
        "--segment",
        choices=SCORES,
        default="1796239371949",
        help="sealed segment start (UTC milliseconds)",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            measure(
                following=args.following,
                manchester=args.manchester,
                segment=args.segment,
            ),
            default=str,
            sort_keys=True,
            indent=2,
        )
    )
