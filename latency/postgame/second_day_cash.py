"""Reconcile the first two sports-day cash balances from cut-off-bounded ledger postings."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal as D
import argparse
import json
from pathlib import Path
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .day_window import START, END
from .engine import BUDGET, CELLS
from .first_day_audit import FIRST
from .service import ROOT


def report(last_segment):
    accounts = {cell: D(bank) for cell, (bank, _, _) in CELLS.items()}
    held, limits, sides, censored = {}, {}, {}, set()
    market_sets = defaultdict(set)
    prints = set()
    cohort = {}
    first_day = json.loads(
        Path(__file__).with_name("first-day-20261202.json").read_bytes()
    )
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        (through,) = db.execute(
            "SELECT through FROM segments WHERE id=?", (last_segment,)
        ).fetchone()
        if through < END:
            raise ValueError("The seal does not cover the second-day endpoint")
        for phase, left, right in (("opening", FIRST, START), ("closing", START, END)):
            query = """SELECT cell,cid,at_ns,kind,body,segment FROM audit
                WHERE at_ns>=? AND at_ns<? AND segment<=? ORDER BY at_ns,seq"""
            for cell, cid, at, kind, raw, segment in db.execute(
                query, (left, right, last_segment)
            ):
                if kind in (
                    "outcome_conflict",
                    "payout_revoked",
                    "late_official_close",
                    "ambiguous_same_token_trade",
                    "incomplete_trade",
                ):
                    raise ValueError(
                        "Cash review required for correction or ambiguous print"
                    )
                if kind not in (
                    "placed",
                    "eligible_print",
                    "order_end",
                    "censored",
                    "settled",
                ):
                    continue
                key = cell, cid
                body = json.loads(raw)
                if phase == "closing":
                    if kind == "eligible_print" and D(body["fill"]) > 0:
                        market_sets["bought"].add(cid)
                        prints.add((segment, body["row"], cid))
                    if kind in ("placed", "censored"):
                        market_sets[kind].add(cid)
                    if kind == "settled" and D(body["known_shares"]) > 0:
                        market_sets["settled_with_positive_shares"].add(cid)
                        if D(body["known_pnl"]) < 0:
                            market_sets["lost"].add(cid)
                if kind == "placed":
                    assert key not in held
                    accounts[cell] -= BUDGET
                    held[key] = BUDGET
                    limits[key] = D(body["price"]) * D(body["shares"])
                    sides[key] = body["side"]
                elif kind == "order_end":
                    amount = D(body["released"])
                    accounts[cell] += amount
                    held[key] -= amount
                elif kind == "censored":
                    censored.add(key)
                    if at == 1796257006085465000:
                        cohort[key] = D(body["known_filled"])
                elif kind == "settled":
                    if key in censored and body["winner"] != sides[key]:
                        earnings = -limits[key]
                    else:
                        earnings = D(body["known_pnl"])
                    accounts[cell] += held.pop(key) + earnings
                    cohort.pop(key, None)
            committed = Counter()
            for (cell, _), amount in held.items():
                committed[cell] += amount
            balances = {
                cell: dict(cash=accounts[cell], committed=committed[cell])
                for cell in sorted(CELLS)
            }
            if phase == "opening":
                opening = balances
                for cell, row in balances.items():
                    expected = first_day["cells"][cell]
                    assert row["cash"] == D(expected["free_cash_floor_usd"]) and row[
                        "committed"
                    ] == D(expected["committed_usd"])
    pending = defaultdict(list)
    for (_, cid), known in cohort.items():
        pending[cid].append(known)
    return dict(
        opening=opening,
        closing=balances,
        distinct_markets={k: len(v) for k, v in sorted(market_sets.items())},
        distinct_positive_prints=len(prints),
        pending_0016={
            cid: dict(orders=len(values), known_shares=[str(q) for q in sorted(values)])
            for cid, values in sorted(pending.items())
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--last-segment", required=True)
    args = parser.parse_args()
    with transfer_lock(DATA):
        balances = report(args.last_segment)
    print(json.dumps(balances, indent=2, sort_keys=True, default=str))
