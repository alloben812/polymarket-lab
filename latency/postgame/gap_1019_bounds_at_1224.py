"""Bound the original censored sports orders using evidence received before 12:24 UTC."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal as D
import json
import sqlite3

from .first_fill import read_evidence
from .gap_1019 import BUDGET, GAP, GAP_SEGMENT, ROOT

STOP = 1796214240000000000
FOOTBALL = "1484715"
# Pre-gap catalog rows for six unresolved markets and the draw in the same game.
MARKET_ROWS = {
    "01796094840399520000.jsonl.zst": (659, 688, 690),
    "01796112570000760000.jsonl.zst": (15272, 15281),
    "01796133540001625000.jsonl.zst": (50265,),
    "01796148990127675000.jsonl.zst": (24,),
}


def report():
    raw, hashes = read_evidence(
        ROOT, [(seg, i) for seg, rows in MARKET_ROWS.items() for i in rows]
    )
    markets = {r["condition_id"]: r for r in raw.values()}
    assert len(markets) == 7 and all(
        r["kind"] == "market" and r["recv_ns"] < GAP for r in markets.values()
    )
    foot = {
        r["slug"].rsplit("-", 1)[-1]: cid
        for cid, r in markets.items()
        if r["event_id"] == FOOTBALL
    }
    assert (
        set(foot) == {"bal", "lar", "draw"}
        and len({r["event_id"] for r in markets.values()}) == 5
    )
    rows = defaultdict(Counter)
    loss_by_match = defaultdict(dict)
    open_sides, winners, settled_sides = {}, {}, {}
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP
        cohort = list(
            db.execute(
                "SELECT cid,cell,body FROM audit WHERE kind='censored' AND at_ns=? AND segment=? ORDER BY cid,cell",
                (GAP, GAP_SEGMENT),
            )
        )
        cids = {c for c, _, _ in cohort}
        assert (
            len(cohort) == len({(c, cell) for c, cell, _ in cohort}) == 188
            and len(cids) == 32
        )
        for cid in cids | {foot["draw"]}:
            assert not db.execute(
                "SELECT 1 FROM audit WHERE cid=? AND at_ns<? AND kind IN ('outcome_conflict','payout_revoked') LIMIT 1",
                (cid, STOP),
            ).fetchone()
        for cid in markets:
            assert not db.execute(
                "SELECT 1 FROM audit WHERE cid=? AND at_ns<? AND kind='market_closed' LIMIT 1",
                (cid, STOP),
            ).fetchone()
        for cid, cell, body in cohort:
            history = [
                (k, t, json.loads(b))
                for k, t, b in db.execute(
                    "SELECT kind,at_ns,body FROM audit WHERE cid=? AND cell=? AND at_ns<? ORDER BY at_ns,seq",
                    (cid, cell, STOP),
                )
            ]
            (order,) = [b for k, t, b in history if k == "placed" and t < GAP]
            quantity, size, price = (
                D(json.loads(body)["known_filled"]),
                D(order["shares"]),
                D(order["price"]),
            )
            assert size * price <= BUDGET < (size + D(".01")) * price
            assert (
                sum(
                    D(b["fill"])
                    for k, t, b in history
                    if k == "eligible_print" and t < GAP
                )
                == quantity
            )
            tail = [k for k, t, _ in history if t >= GAP]
            assert (
                tail in (["censored"], ["censored", "settled"]) and 0 <= quantity < size
            )
            row = rows[cell]
            if tail[-1] == "settled":
                paid = history[-1][2]
                assert paid["uncertain"] and paid["closed_ms"] * 10**6 > GAP
                assert (
                    paid["winner"] == order["side"]
                    and D(paid["known_shares"]) == quantity
                )
                assert D(paid["known_pnl"]) == (1 - price) * quantity
                assert winners.setdefault(cid, paid["winner"]) == paid["winner"]
                settled_sides.setdefault(cid, {})[cell] = [quantity, size]
                row.update(
                    settled=1,
                    settled_shares_low=quantity,
                    settled_shares_high=size,
                    known_pnl=D(paid["known_pnl"]),
                    settled_pnl_high=(1 - price) * size,
                )
                continue
            assert quantity == 0
            m = markets[cid]
            side = m["outcomes"][m["tokens"].index(order["side"])]
            assert open_sides.setdefault(cid, side) == side
            if m["event_id"] == FOOTBALL:
                assert cid in (foot["bal"], foot["lar"]) and side == "No"
            else:
                assert m["sport"] == "tennis"
            costs = loss_by_match[cell]
            # At most one team wins this match, so at most one of its two NO orders loses.
            costs[m["event_id"]] = max(costs.get(m["event_id"], D(0)), price * size)
            row.update(open=1, open_shares_high=size, open_pnl_high=(1 - price) * size)
    assert (
        set(open_sides) == markets.keys() - {foot["draw"]}
        and len(winners) == 26
        and len(rows) == 8
    )
    for cell, row in rows.items():
        row["open_pnl_low"] = -sum(loss_by_match[cell].values())
        row["total_pnl_low"] = row["known_pnl"] + row["open_pnl_low"]
        row["total_pnl_high"] = row["settled_pnl_high"] + row["open_pnl_high"]
    return dict(
        cutoff_exclusive_ns=STOP,
        gap_ns=GAP,
        settled_winning_tokens=winners,
        settled_shares_by_market_and_cell=settled_sides,
        open_sides={markets[c]["slug"]: v for c, v in open_sides.items()},
        market_files_sha256=hashes,
        cells=rows,
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, default=str))
