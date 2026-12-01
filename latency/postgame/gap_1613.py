"""Verify the 16:13 UTC receipt gap, per-account exposure and overlap with earlier episodes."""

from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .capture import ROOT, read_segment
from .first_fill import utc
from .gaps_1151 import report


GAP = "01796141580025871000.jsonl.zst"
RESUMED = "01796141612961143000.jsonl.zst"
END = 1796141700000000000  # 16:15 UTC, exclusive.
PREVIOUS = (
    "gaps-1151-20261201.json",
    "gap-1405-20261201.json",
    "jolts-recovery-20261201.json",
)


def receipt():
    data = report(
        first=GAP, last=RESUMED, expected_windows=1, end=END, metadata_rows=()
    )
    (window,) = data["windows"]
    marker = next(
        r
        for r in read_segment(ROOT / "segments" / GAP)
        if r["kind"] == "gap" and not r.get("condition_id")
    )
    if (
        marker["recv_ns"] != marker["since_ns"]
        or utc(marker["recv_ns"]) != window["last_wire"]["received"]
    ):
        raise ValueError("gap is not attached to the last wire receipt")
    subscribed = set()
    books = {}
    for row in read_segment(ROOT / "segments" / RESUMED):
        if row["kind"] == "subscription":
            if row["operation"] != "subscribe":
                raise ValueError("unexpected unsubscribe in initial snapshot")
            subscribed.update(row["assets"])
        if row["kind"] == "book":
            books[row["asset_id"]] = row["condition_id"]
    paired = Counter(books.values())
    if not books.keys() <= subscribed or any(n != 2 for n in paired.values()):
        raise ValueError("incomplete pair in recovered markets")
    data["first_resumed_segment"] = dict(
        subscribed_tokens=len(subscribed),
        tokens_with_books=len(books),
        markets_with_both_books=len(paired),
    )
    with closing(
        sqlite3.connect(
            f"{(ROOT / 'paper.sqlite').resolve().as_uri()}?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")

        def affected(segment):
            return {
                cid
                for (cid,) in db.execute(
                    "select distinct cid from audit where segment=? and kind='censored'",
                    (segment,),
                )
            }

        current = affected(GAP)
        prior_union = set()
        overlaps = {}
        for filename in PREVIOUS:
            previous = json.loads(Path(__file__).with_name(filename).read_bytes())
            markets = set().union(
                *(affected(row["segment"]) for row in previous["per_control"])
            )
            overlaps[filename] = dict(
                affected=len(markets), shared_with_current=len(markets & current)
            )
            prior_union.update(markets)
        data["distinct_markets"] = dict(
            previous=overlaps,
            current=len(current),
            shared_with_prior=len(current & prior_union),
            all_four=len(prior_union | current),
        )
        ledger = Counter(
            dict(
                db.execute(
                    "select kind,count(*) from audit where at_ns>=? and at_ns<? group by kind",
                    (marker["since_ns"], END),
                )
            )
        )
        data["ledger_rows_from_last_wire_to_cutoff"] = {
            k: ledger[k]
            for k in (
                "censored",
                "gap",
                "order_end",
                "eligible_print",
                "settled",
                "placed",
                "not_placed",
            )
        }
    return data


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2))
