"""Replay the 14:05 postgame gap, independent catalogue updates, and restored depth."""

from collections import Counter
from contextlib import closing
from decimal import Decimal
import json
import sqlite3

from .capture import ROOT, read_segment
from .first_fill import utc
from .gaps_1151 import report

FIRST = "01796133930004143000.jsonl.zst"
LAST = "01796133999716507000.jsonl.zst"
END = 1796134080000000000  # 14:08 UTC exclusive


def receipt():
    result = report(
        first=FIRST,
        last=LAST,
        end=END,
        expected_windows=1,
        metadata_rows=(8, 220, 231, 363),
    )
    (window,) = result["windows"]
    start = None
    for row in read_segment(ROOT / "segments" / FIRST):
        if row["kind"] == "gap" and not row.get("condition_id"):
            start = row["since_ns"]
    controls = Counter()
    seeds = {}
    before_wire = True
    resume = None
    for row in read_segment(ROOT / "segments" / LAST):
        if row["kind"] == "connected":
            resume = row["until_ns"]
            before_wire = False
        if before_wire:
            controls[row["kind"]] += 1
        if row["kind"] == "book":
            seeds.setdefault((row["condition_id"], row["asset_id"]), row["recv_ns"])
    if window["last_wire"]["received"] != utc(start) or window["first_data"][
        "received"
    ] != utc(resume):
        raise ValueError("wire bounds differ from catalogue window")
    pairs = Counter(cid for cid, _ in seeds)
    if not pairs or any(n != 2 for n in pairs.values()):
        raise ValueError("unpaired market reseed")
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        rows = db.execute(
            "select cid,kind,at_ns,body from audit where at_ns>? and at_ns<? order by seq",
            (start, resume),
        ).fetchall()
    settled = [(cid, json.loads(body)) for cid, k, _, body in rows if k == "settled"]
    result["before_wire_resumed"] = dict(
        local_record_kinds=controls,
        ledger_kinds=Counter(row[1] for row in rows),
        distinct_markets_settled=len({cid for cid, _ in settled}),
        settled_rows_with_positive_known_shares=sum(
            Decimal(v["known_shares"]) > 0 for _, v in settled
        ),
        paper_order_activity=sum(
            r[1] in ("placed", "eligible_print", "not_placed") for r in rows
        ),
    )
    result["paired_reseeding"] = dict(
        markets=len(pairs),
        tokens=len(seeds),
        first_book=utc(min(seeds.values())),
        last_first_book=utc(max(seeds.values())),
    )
    return result


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
