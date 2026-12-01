"""Replay the 239→240 counter and the Coventry 2–0 relay against sealed books."""

import json

from latency.sources.analyze import read_feed, reduce_chunk
from .ankara_1c_check import ROOT, digest, inspect


def measure():
    folder = ROOT / "1796161209715"
    saved = json.loads((ROOT / "reduced" / (folder.name + ".json")).read_bytes())
    hashes = {p.name: digest(p) for p in folder.glob("*.gz")}
    assert hashes == saved["files"]
    hashes["manifest.json"] = digest(folder / "manifest.json")
    assert hashes["manifest.json"] == saved["manifest_sha256"]
    replay = reduce_chunk(folder)
    for field in ("facts", "first_reaction_counts", "errors"):
        assert replay[field] == saved[field]
    markets = {
        m["condition_id"]: m
        for m in json.loads((folder / "manifest.json").read_bytes())["markets"]
    }
    rows = []
    for f in replay["facts"]:
        m = markets[f["condition_id"]]
        side = f["outcome"]
        assert m["tokens"][side] == f["token"] and m["source"] == f["source"]
        assert f["source_ms"] is None and not f["final"] and not f["independent"]
        react = f["first_reaction"]
        marks = {"source_received": f["received_ms"]}
        if (gone := react["first_ask_withdrawal_before_quote_ms"]) is not None:
            marks.update(before_ask_removed=gone - 1, ask_removed=gone)
        _, view = inspect(folder.name, marks, slug=m["slug"])
        trade = react["trade"]["received_ms"]
        prints = [p for p in view["prints"] if p[0] == trade and p[1] == side]
        assert len(prints) == int(trade is not None)
        rows.append(
            dict(
                slug=m["slug"],
                cid=f["condition_id"],
                token=f["token"],
                side=side,
                key=f["key"],
                reaction=react,
                first_print=prints,
                direct_top={
                    k: v["sides"][side]["bid_ask"] for k, v in view["observed"].items()
                },
                previous_quality=f["previous_reading_diagnostic"]["quality"],
                at_receipt_quality=f["receipt_baseline_diagnostic"]["quality"],
                missing_inputs=f["missing_inputs"],
                paper=f["paper"],
            )
        )
    (counter,) = [f for f in replay["facts"] if f["family"] == "counters"]
    polls = [
        [r["ms"], r["total"], r["counter_complete"], r["corrected"]]
        for r in read_feed(folder / "xtracker.jsonl.gz")
        if r["t"] == "source_poll"
        and r["event"] == counter["event"]
        and counter["previous_ms"] <= r["ms"] <= counter["received_ms"]
    ]
    assert [p[1:] for p in polls] == [[239, False, False], [240, False, False]]
    return dict(
        inputs=hashes,
        end_ms=replay["end"],
        source_polls=polls,
        coverage=replay["first_reaction_counts"],
        markets=rows,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), default=str, indent=2, sort_keys=True))
