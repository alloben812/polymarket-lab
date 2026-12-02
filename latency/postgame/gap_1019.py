"""Audit the 2 December 10:19 UTC sports-feed gap and its first subsequent settlement."""

from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from .capture import gap_audit, read_segment
from .engine import BUDGET, CELLS
from .first_fill import ROOT, read_evidence, utc
from .first_uncertain_settlements import check
from .gaps_1151 import wire_windows


GAP_SEGMENT = "01796206740190980000.jsonl.zst"
RESUMED_SEGMENT = "01796206811447554000.jsonl.zst"
GAP = 1796206761409675000
STOP = 1796207400000000000  # 2026-12-02 10:30 UTC exclusive.
OUTCOME = [
    ("01796206950007918000.jsonl.zst", 32487),
    ("01796207310007972000.jsonl.zst", 26459),
    ("01796207310007972000.jsonl.zst", 26460),
]


def receipt():
    paths = [ROOT / "segments" / n for n in (GAP_SEGMENT, RESUMED_SEGMENT)]
    (window,), _ = wire_windows(paths, expected_windows=1)
    check(window["last_wire"]["received"] == utc(GAP), "wrong last wire event")
    subscribed, books = set(), {}
    for r in read_segment(paths[1]):
        if r["kind"] == "subscription":
            check(r["operation"] == "subscribe", "scope changed during recovery")
            subscribed.update(r["assets"])
        elif r["kind"] == "book":
            books.setdefault(r["asset_id"], (r["condition_id"], r["recv_ns"]))
    pairs = Counter(cid for cid, ns in books.values())
    check(set(books) == subscribed and set(pairs.values()) == {2}, "partial reseed")
    src, hashes = read_evidence(ROOT, OUTCOME)
    hashes.update({p.name: sha256(p.read_bytes()).hexdigest() for p in paths})
    ws, market, settle = (src[ref] for ref in OUTCOME)
    cid, winner = market["condition_id"], market["winner_token"]
    side = market["outcomes"][market["tokens"].index(winner)]
    check(
        [r["kind"] for r in (ws, market, settle)]
        == ["market_resolved", "market", "settlement"]
        and market["closed"]
        and all(
            r["winner_token"] == winner and r["condition_id"] == cid
            for r in (ws, settle)
        )
        and market["closed_ms"] == settle["closed_ms"]
        and GAP < ws["recv_ns"] < settle["recv_ns"] < STOP,
        "unconfirmed outcome",
    )

    stats = {
        c: dict(
            unknown_orders=0,
            partially_bought=0,
            fully_bought_before_gap=0,
            known_cost_in_unknown_orders=D(0),
            possible_extra_cost=D(0),
        )
        for c in CELLS
    }
    partial, full, current = {}, {}, set()
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        check(
            db.execute("select max(through) from segments").fetchone()[0] >= STOP,
            "incomplete window",
        )
        prev = {
            c
            for (c,) in db.execute(
                "select distinct cid from audit where kind='censored' and at_ns<?",
                (GAP,),
            )
        }
        query = """select a.cid,a.cell,a.kind,a.body,p.body from audit a join audit p
                   on a.cid=p.cid and a.cell=p.cell and p.kind='placed' and p.at_ns < a.at_ns
                   where a.at_ns=? and a.segment=? and a.kind in ('censored','order_end') order by a.cid,a.cell"""
        seen = set()
        for c, cell, kind, body, placed in db.execute(query, (GAP, GAP_SEGMENT)):
            check((c, cell) not in seen, "multiple matching placements")
            seen.add((c, cell))
            b, p = json.loads(body), json.loads(placed)
            size, price = D(p["shares"]), D(p["price"])
            if kind == "order_end":
                check(
                    b["reason"] == "fully_filled_before_gap" and D(b["filled"]) == size,
                    "invalid completed order",
                )
                stats[cell]["fully_bought_before_gap"] += 1
                full.setdefault(c, {})[cell] = size
                continue
            current.add(c)
            known = D(b["known_filled"])
            check(
                b["reason"] == "no_receipts" and 0 <= known < size,
                "invalid uncertain order",
            )
            stats[cell]["unknown_orders"] += 1
            stats[cell]["known_cost_in_unknown_orders"] += known * price
            stats[cell]["possible_extra_cost"] += (size - known) * price
            if known:
                prints = db.execute(
                    "select body from audit where cid=? and cell=? and at_ns<? and kind='eligible_print'",
                    (c, cell, GAP),
                )
                check(
                    sum((D(json.loads(v)["fill"]) for (v,) in prints), D(0)) == known,
                    "prior purchases differ",
                )
                stats[cell]["partially_bought"] += 1
                partial.setdefault(c, {})[cell] = known
        accounts = {}
        for c, cell, at, segment, raw, praw in db.execute(
            """select s.cid,s.cell,s.at_ns,s.segment,s.body,p.body from audit s
                join audit x on s.cid=x.cid and s.cell=x.cell and x.kind='censored' and x.at_ns=?
                join audit p on s.cid=p.cid and s.cell=p.cell and p.kind='placed'
                where s.kind='settled' and s.at_ns>=? and s.at_ns<? order by s.cid,s.cell""",
            (GAP, GAP, STOP),
        ):
            b, p = json.loads(raw), json.loads(praw)
            check(
                c == cid
                and cell not in accounts
                and segment == OUTCOME[-1][0]
                and at == settle["recv_ns"]
                and p["side"] == b["winner"] == winner
                and b["closed_ms"] == market["closed_ms"]
                and b["uncertain"]
                and D(b["known_shares"]) == D(b["known_pnl"]) == 0,
                "unexpected settlement",
            )
            accounts[cell] = dict(
                known_shares=D(0),
                possible_shares_upper=D(p["shares"]),
                confirmed_pnl_usd=D(0),
                cash_release_floor_usd=BUDGET,
            )
        check(set(accounts) == set(CELLS), "incomplete first settlement")
        check(
            not db.execute(
                "select 1 from audit where cid=? and kind in ('payout_revoked','outcome_conflict') and at_ns<? limit 1",
                (cid, STOP),
            ).fetchone(),
            "conflicting outcome",
        )
        gap_market_count = db.execute(
            "select count(distinct cid) from audit where kind='gap' and at_ns=?", (GAP,)
        ).fetchone()[0]
    return dict(
        cutoff_exclusive=utc(STOP),
        wire=window,
        wire_audit=gap_audit(paths),
        subscribed_tokens=len(subscribed),
        fully_reseeded_markets=len(pairs),
        last_initial_book_utc=utc(max(t for c, t in books.values())),
        ledger_markets_receiving_gap=gap_market_count,
        previously_uncertain_markets=len(prev),
        affected_markets=len(current),
        overlap=len(prev & current),
        cumulative_uncertain_markets=len(prev | current),
        scenarios=stats,
        partially_bought_shares=partial,
        fully_filled_shares=full,
        first_settlement=dict(
            market=market["slug"],
            winner=side,
            official_close_utc=utc(market["closed_ms"] * 10**6),
            ws_received=utc(ws["recv_ns"]),
            gamma_received=utc(market["source_received_ms"] * 10**6),
            booked=utc(settle["recv_ns"]),
            accounts=accounts,
            source_rows=OUTCOME,
        ),
        segment_sha256=hashes,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2, default=str))
