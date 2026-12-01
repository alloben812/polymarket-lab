"""Verify a bracket crossed between recorded XTracker samples on December 1."""

from collections import Counter, defaultdict
import json

from latency.sources.analyze import read_feed
from latency.sources.reports.ankara_1c_check import ROOT, digest, inspect
from latency.sources.reports.beijing_8c_check import utc

CHUNKS = ("1796134536316", "1796135217025")
SLUG = "elon-musk-of-tweets-november-24-december-1-2026-300-319"


def main():
    counter = []
    raw_hash = {}
    books = []
    for chunk in CHUNKS:
        folder = ROOT / chunk
        manifest = json.loads((folder / "manifest.json").read_bytes())
        reduced = json.loads((ROOT / "reduced" / (chunk + ".json")).read_bytes())
        path = folder / "xtracker.jsonl.gz"
        assert digest(path) == reduced["files"][path.name]
        series = defaultdict(list)
        for r in read_feed(path):
            if r["t"] == "source_poll":
                series[r["event"]].append(r)
        counter.append(series)
        first = chunk == CHUNKS[0]
        sample = series[SLUG.rsplit("-300-319", 1)[0]][-1 if first else 0]
        m, result = inspect(
            chunk, {"sample": sample["ms"]}, slug=SLUG, include_quotes=True
        )
        if books:
            assert (
                m["tokens"] == books[0][0]["tokens"]
                and m["condition_id"] == books[0][0]["condition_id"]
            )
        assert (
            m["source"] == "XTracker (Polymarket Post Counter)" and not m["independent"]
        )
        assert all(f["condition_id"] != m["condition_id"] for f in reduced["facts"])
        raw_hash[chunk] = dict(
            xtracker=digest(path),
            manifest=result["sha256"]["manifest.json"],
            book=result["sha256"]["book.jsonl.gz"],
        )
        books.append((m, result))
        assert any(r["slug"] == SLUG for r in manifest["markets"])
    before, after = counter
    event = books[0][0]["event"]
    latest, restored = before[event][-1], after[event][0]
    assert latest["total"] == 314 and restored["total"] == 320
    assert not latest["counter_complete"] and not restored["counter_complete"]
    print("Condition", books[0][0]["condition_id"])
    for e in sorted(before):
        a, b = before[e][-1], after[e][0]
        print(
            e,
            utc(a["ms"]),
            a["total"],
            utc(b["ms"]),
            b["total"],
            "unobserved ms",
            b["ms"] - a["ms"],
        )
    for _, r in books:
        o = r["observed"]["sample"]
        print(
            o["time"],
            json.dumps({k: v["bid_ask"] for k, v in o["sides"].items()}, default=str),
        )
    earlier, later = [r for _, r in books]
    last_offer = max(
        t for t, _, (_, ask) in earlier["bbo_changes"]["No"] if ask is not None
    )
    gone = next(
        t
        for t, _, (_, ask) in earlier["bbo_changes"]["No"]
        if t > last_offer and ask is None
    )
    assert all(ask is None for _, _, (_, ask) in later["bbo_changes"]["No"])
    q0 = restored["ms"]
    print(
        "last earlier ask change",
        utc(last_offer),
        "empty",
        utc(gone),
        "ms before 320",
        q0 - gone,
    )
    print(
        "last earlier wire",
        utc(earlier["last_frame"]),
        "next valid BBO",
        utc(later["bbo_changes"]["No"][0][0]),
    )
    print(
        "pre/post-reading NO prints",
        [r for r in later["prints"] if r[0] < q0][-1],
        [r for r in later["prints"] if r[0] > q0][0],
    )
    prints = [
        r for x in (earlier, later) for r in x["prints"] if latest["ms"] < r[0] < q0
    ]
    print(
        "captured prints between reads",
        dict(sorted(Counter((r[1], r[2]) for r in prints).items())),
    )
    print("hashes", json.dumps(raw_hash, sort_keys=True))


if __name__ == "__main__":
    main()
