"""Verify the 20:49 partially filled cohort and the subsequent Luton position."""

from contextlib import closing
from decimal import Decimal as D
import json
import sqlite3

from .first_fill import ROOT, audit_rows, read_evidence, utc

GAP = 1796158193756184000
STOP = 1796162760000000000  # December 1, 22:06 UTC, exclusive.
# Frozen Gamma winners, with zero-based physical row in the decompressed segment.
WINNERS = [
    ("01796161830012502000.jsonl.zst", 73229),  # HAP
    ("01796162280082187000.jsonl.zst", 17782),  # Levante
    ("01796162280082187000.jsonl.zst", 17798),  # Luton
    ("01796162730005808000.jsonl.zst", 17749),  # MTA
]


def verify():
    winners, hashes = read_evidence(ROOT, WINNERS)
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        assert db.execute("select max(through) from segments").fetchone()[0] >= STOP
        affected = {
            (cid, cell): D(raw)
            for cid, cell, raw in db.execute(
                "select cid,cell,body->>'$.known_filled' from audit where kind='censored' and at_ns=?",
                (GAP,),
            )
        }
        totals = db.execute(
            """select count(*),count(distinct s.cid),
               sum(s.body->>'$.winner'=p.body->>'$.side'),sum(cast(s.body->>'$.known_shares' as real)>0)
               from audit x join audit s on x.cid=s.cid and x.cell=s.cell and s.kind='settled'
               join audit p on s.cid=p.cid and s.cell=p.cell and p.kind='placed'
               where x.kind='censored' and x.at_ns=? and s.at_ns<?""",
            (GAP, STOP),
        ).fetchone()
        print(
            "gap: affected orders / CIDs", len(affected), len({k[0] for k in affected})
        )
        print("settled orders / CIDs / winning sides / known positive", *totals)
        positive = {key for key, qty in affected.items() if qty > 0}
        matched = set()
        for pointer in WINNERS:
            m = winners[pointer]
            cid, win = m["condition_id"], m["winner_token"]
            assert m["kind"] == "market" and m["closed"] and win in m["tokens"]
            rows = audit_rows(db, cid, STOP)
            orders = {r["cell"]: r["body"] for r in rows if r["kind"] == "placed"}
            closed = [r for r in rows if r["kind"] == "market_closed"]
            assert [r["body"]["winner"] for r in closed] == [None, win]
            assert (
                closed[-1]["at"] == m["recv_ns"]
                and closed[-1]["body"]["closed_ms"] == m["closed_ms"]
            )
            paid = [r for r in rows if r["kind"] == "settled"]
            print(
                m["slug"],
                cid,
                m["outcomes"][m["tokens"].index(win)],
                "Gamma close / closed without winner / catalog receipt / paper payment",
                utc(m["closed_ms"] * 1_000_000),
                utc(closed[0]["at"]),
                utc(m["source_received_ms"] * 1_000_000),
                utc(m["recv_ns"]),
            )
            for row in sorted(paid, key=lambda r: r["cell"]):
                cell, b = row["cell"], row["body"]
                key = (cid, cell)
                q, price = D(b["known_shares"]), D(orders[cell]["price"])
                assert (
                    row["at"] == m["recv_ns"]
                    and b["winner"] == orders[cell]["side"] == win
                )
                assert D(b["known_pnl"]) == q - q * price and b["uncertain"] == (
                    key in affected
                )
                assert q == sum(
                    D(r["body"]["fill"])
                    for r in rows
                    if r["kind"] == "eligible_print" and r["cell"] == cell
                )
                if key in positive:
                    assert q == affected[key]
                    matched.add(key)
                print(
                    " ",
                    cell,
                    "shares/cost/payout/pnl",
                    q,
                    q * price,
                    q,
                    b["known_pnl"],
                    "uncertain",
                    b["uncertain"],
                )
        assert positive == matched
        print(
            "all-study negative known settlements",
            db.execute(
                "select count(*) from audit where kind='settled' and at_ns<? and cast(body->>'$.known_pnl' as real)<0",
                (STOP,),
            ).fetchone()[0],
        )
        print("Gamma files sha256", json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    verify()
