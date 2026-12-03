"""Check direct deadline-market offers after the initial $0.99 books, through 00:55 UTC."""

from collections import Counter
from decimal import Decimal
import gzip
import json

from latency.book_gate.part_b_net import DATA, transfer_lock
from .annual_windows import quote_at_five
from .recorder import Depth
from .spotify_gap_0832 import HOME, digest, entries, path, stamp, universe
from .time_release_dates_0039 import GAMMA, NEW

FILES = (NEW, "01796258400001322000", "01796258700013327000", "01796259000009378000")
IDS = {"7549217", "7549218", "7549219"}


def report():
    assert (
        digest(GAMMA)
        == "fb21e9bc85b509332145baf8593d713521505f5ce0557674d0a6c759613cd435"
    )
    event = json.loads(gzip.decompress(GAMMA.read_bytes()))[0]["event"]
    tracked = {m["conditionId"]: m for m in event["markets"] if m["id"] in IDS}
    assert len(tracked) == 3
    rows = {
        c: dict(
            label=m["groupItemTitle"],
            first_under_limit=None,
            first_yes_bbo_under_limit=None,
            first_50=None,
            max_usd="0",
            invalid_depth_receipts=0,
            counts=Counter(),
            no_top_change=None,
            last_direct_no=None,
        )
        for c, m in tracked.items()
    }
    depths = {c: Depth() for c in rows}
    session = confirmed = None
    for name in FILES:
        for kind, wall, _, payload in entries(path(name)):
            if kind == "header":
                assert (
                    session is None
                    and payload["session"] == wall
                    and not payload["checkpoints"]
                ) or (session == payload["session"] and confirmed == wall)
                session = payload["session"]
                scope = universe(HOME, payload)
                indexes = {}
                for m in scope.markets:
                    cid = m["condition_id"]
                    if cid not in tracked:
                        continue
                    assert m["tokens"] == json.loads(
                        tracked[cid]["clobTokenIds"]
                    ) and m["outcomes"] == ["Yes", "No"]
                    for t, s in zip(m["tokens"], m["outcomes"], strict=True):
                        indexes[scope.tokens[t]["i"]] = cid, s
                assert len(indexes) == 6
            if kind == "end":
                assert payload["reason"] == "rotate"
                confirmed = payload["confirmed_ns"]
            if kind != "frame":
                continue
            changed = set()
            for update in payload:
                tag, i = update[:2]
                if i not in indexes:
                    continue
                cid, side = indexes[i]
                row = rows[cid]
                row["counts"][tag] += 1
                if (
                    tag == "q"
                    and side == "Yes"
                    and row["first_yes_bbo_under_limit"] is None
                ):
                    if update[4] is not None and Decimal(update[4]) <= Decimal("0.95"):
                        row["first_yes_bbo_under_limit"] = dict(
                            utc=stamp(wall), bid=update[3], ask=update[4]
                        )
                if tag in ("s", "d") and side == "Yes":
                    depths[cid].apply(update, wall)
                    changed.add(cid)
                if tag in ("m", "b") and side == "No":
                    bid, ask = update[3:5]
                    if tag == "m":
                        bid, ask = bid[0] if bid else None, ask[0] if ask else None
                    row["last_direct_no"] = dict(utc=stamp(wall), bid=bid, ask=ask)
                    if (bid, ask) != ("0.01", "0.99") and row["no_top_change"] is None:
                        row["no_top_change"] = row["last_direct_no"]
            for cid in changed:
                row = rows[cid]
                q = quote_at_five(depths[cid])
                b = depths[cid].levels()
                snap = dict(
                    utc=stamp(wall),
                    known=b is not None,
                    bid=b["bids"][0] if b and b["bids"] else None,
                    ask=q.get("best_ask"),
                    usd_under_limit=q["displayed_usd"],
                )
                if b is None:
                    row["invalid_depth_receipts"] += 1
                row["last_depth"] = snap
                if (
                    q["state"] in ("at_least_50", "positive_below_50")
                    and row["first_under_limit"] is None
                ):
                    row["first_under_limit"] = snap
                if q["state"] == "at_least_50" and row["first_50"] is None:
                    row["first_50"] = snap
                if Decimal(q["displayed_usd"] or "0") > Decimal(row["max_usd"]):
                    row["max_usd"] = q["displayed_usd"]
    return dict(
        rows=rows,
        through=stamp(confirmed),
        source_sha256={n: digest(path(n)) for n in FILES},
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2))
