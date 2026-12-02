"""Compare local receipt times during the 2 December 19:53 sports disconnect."""

from collections import Counter
from contextlib import closing
from hashlib import file_digest
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.forward_paper.postgame_overlap_1722 import report as btc_report
from latency.run import DATA
from latency.sources.analyze import read_feed
from .first_fill import utc
from .gaps_1151 import wire_windows

START_NS = 1796241219269964000
END_NS = 1796241311301693000
MINUTES = {
    29937353: "d45dc41e11b7e3fd988b2c08ea4fc6d991983c7c716f3b2aaf5ca59494198059",
    29937354: "308d07db45c4f0e3fd1617d77b7fc5d81683ce4a4118ce6738896cd2003ce760",
    29937355: "475f5a65bbfef00a17b3942cd5c2f45ae1944dac5781326485c91b9f3927fa17",
}
BOOK_SHA = "addcb46492650e46f9fd6b4f9a549e6e1eeac33070019d31336042c6918dc979"
SPORT_SHA = "4905379aea0390bd32dcba724cdeca1753dee4ec72707da375d8757730a3ab7a"


def report():
    root = DATA / "sources"
    first = root / "1796240675275"
    reduced = json.loads((root / "reduced" / (first.name + ".json")).read_bytes())
    following = json.loads((root / "1796241311308/manifest.json").read_bytes())
    facts = [row for row in reduced["facts"] if row.get("final")]
    assert len(facts) == 2 and len({f["condition_id"] for f in facts}) == 2
    assert all(f["event"] == "lal-rso-rea-2026-12-02" for f in facts)
    ticks = []
    kinds = Counter()
    markers = []
    sport_paths = [
        DATA / "postgame/segments" / (name + ".jsonl.zst")
        for name in ("01796241210005546000", "01796241311176311000")
    ]
    with transfer_lock(DATA):
        (sport,), end = wire_windows(sport_paths, expected_windows=1)
        assert sport["last_wire"]["received"] == utc(START_NS) and end == END_NS
        for filename, expected in (
            ("sports.jsonl.gz", SPORT_SHA),
            ("book.jsonl.gz", BOOK_SHA),
        ):
            with (first / filename).open("rb") as stream:
                assert (
                    file_digest(stream, "sha256").hexdigest()
                    == reduced["files"][filename]
                    == expected
                )
        observed = {
            (r["ms"], r["f"]["condition_id"])
            for r in read_feed(first / "sports.jsonl.gz")
            if r["t"] == "fact" and r["f"].get("final")
        }
        assert observed == {(f["received_ms"], f["condition_id"]) for f in facts}
        assert reduced["end"] * 10**6 < END_NS < following["start"] * 10**6
        for row in read_feed(first / "book.jsonl.gz"):
            ms = row["ms"]
            if START_NS // 10**6 < ms < END_NS // 10**6:
                if row["t"] == "market":
                    ticks.append(ms)
                    kinds[row["e"]["event_type"]] += 1
                elif row["t"] in {"segment", "gap"}:
                    markers.append([row["t"], ms])
    timeline = []
    with closing(
        sqlite3.connect(
            (DATA / "postgame/paper.sqlite").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        for fact in facts:
            counts = Counter()
            reasons = Counter()
            placed_at = set()
            for kind, at, body in db.execute(
                "SELECT kind, at_ns, body FROM audit WHERE cid=? AND at_ns<=?",
                (fact["condition_id"], START_NS),
            ):
                counts[kind] += 1
                if kind == "placed":
                    placed_at.add(at)
                if kind == "not_placed":
                    reasons[json.loads(body)["reason"]] += 1
            timeline.append(
                dict(
                    cid=fact["condition_id"],
                    outcome=fact["outcome"],
                    final_ms=fact["received_ms"],
                    previous_ms=fact["previous_ms"],
                    quote_quality=fact["first_reaction"]["quote"]["quality"],
                    paper_44=fact["paper"],
                    audit_511=counts,
                    paper_placed_ns=sorted(placed_at),
                    not_placed_reasons=reasons,
                )
            )
    assert ticks and min(ticks) > START_NS // 10**6 and max(ticks) <= reduced["end"]
    return dict(
        sport=sport,
        btc=btc_report(START_NS, END_NS, MINUTES),
        hashes_btc=MINUTES,
        source_44=dict(
            book_sha256=BOOK_SHA,
            sports_sha256=SPORT_SHA,
            market_rows=len(ticks),
            event_types=kinds,
            first_ms=min(ticks),
            last_ms=max(ticks),
            markers=markers,
            file_ended_ms=reduced["end"],
            next_manifest_ms=following["start"],
        ),
        madrid=timeline,
    )


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2))
