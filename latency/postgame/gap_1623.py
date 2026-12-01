"""Verify the 16:23 UTC interruption, the three affected markets and independent budgets."""

from collections import defaultdict
from contextlib import closing
import json
import sqlite3

from .capture import ROOT
from .engine import CELLS
from .first_fill import read_evidence, utc
from .gaps_1151 import CATALOG, report
from .jolts_recovery import connection_books


GAP = "01796142180028196000.jsonl.zst"
RESUMED = "01796142193702728000.jsonl.zst"
END = 1796142240 * 10**9  # 16:24 UTC exclusive.
LATE_START = 1796125870746618000  # 11:51:10.746618, inclusive.


def receipt():
    data = report(
        first=GAP, last=RESUMED, end=END, expected_windows=1, metadata_rows=()
    )
    source, hashes = read_evidence(ROOT, [(CATALOG, i) for i in (358, 430, 438)])
    data["files_sha256"].update(hashes)
    by_cid = {r["condition_id"]: r for r in source.values()}
    with closing(
        sqlite3.connect(
            f"{(ROOT / 'paper.sqlite').resolve().as_uri()}?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        seen = set()
        late = set()
        current = set()
        segments = defaultdict(set)
        by_segment_rows = defaultdict(int)
        earliest = {}
        for seg, at, cid in db.execute(
            "select segment,at_ns,cid from audit where kind='censored' and at_ns<? order by at_ns,seq",
            (END,),
        ):
            segments[seg].add(cid)
            by_segment_rows[seg] += 1
            earliest.setdefault(seg, at)
            if seg == GAP:
                current.add(cid)
            else:
                seen.add(cid)
                if at >= LATE_START:
                    late.add(cid)
        if current != by_cid.keys():
            raise ValueError("newly uncertain markets disagree with catalogue")
        data["distinct_markets_with_uncertain_orders"] = dict(
            since_1151_utc=utc(LATE_START),
            previous_since_1151=len(late),
            shared_with_previous_since_1151=len(current & late),
            since_1151_including_current=len(late | current),
            previous_since_launch=len(seen),
            shared_with_previous_since_launch=len(current & seen),
            since_launch_including_current=len(seen | current),
            all_episodes=[
                dict(
                    last_wire=utc(earliest[seg]),
                    segment=seg,
                    markets=len(markets),
                    scenario_orders=by_segment_rows[seg],
                )
                for seg, markets in segments.items()
            ],
        )
        affected = []
        for cid in sorted(current):
            m = by_cid[cid]
            actions = {}
            sides = set()
            for cell, kind, body in db.execute(
                "select cell,kind,body from audit where cid=? and kind in ('placed','not_placed') and at_ns<=? order by seq",
                (cid, earliest[GAP]),
            ):
                if cell in actions:
                    raise ValueError("multiple placements in scenario")
                order = json.loads(body)
                actions[cell] = kind if kind == "placed" else order["reason"]
                if kind == "placed":
                    sides.add(order["side"])
            if set(actions) != set(CELLS) or len(sides) != 1:
                raise ValueError("insufficient placement evidence")
            side = next(iter(sides))
            affected.append(
                dict(
                    market=m["slug"],
                    cid=cid,
                    quoted_side=m["outcomes"][m["tokens"].index(side)],
                    action_by_account=actions,
                )
            )
        data["affected_markets"] = affected
        data["ledger_since_interruption_through_cutoff"] = dict(
            db.execute(
                "select kind,count(*) from audit where at_ns>=? and at_ns<? group by kind order by kind",
                (earliest[GAP], END),
            )
        )
    subscribed, books, _, _ = connection_books([ROOT / "segments" / RESUMED])
    if subscribed != books.keys() or len(subscribed) % 2:
        raise ValueError("incomplete first segment reseed")
    data["first_resumed_segment"] = dict(
        subscribed_assets=len(subscribed),
        all_received_books=True,
        last_first_book=utc(max(t for t, _ in books.values())),
    )
    return data


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
