"""Verify the last 12:45-cohort payout and the separate 15:14 sports gap through 15:23 UTC."""

from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from .capture import gap_audit
from .first_fill import ROOT, read_evidence, utc
from .gap_1440 import books
from .gaps_1151 import wire_windows
from .gaps_1245 import confirmed_shares

OLD = 1796215532769377000
GAP = 1796224491075144000
STOP = 1796224980000000000
FIRST = "01796224475453301000.jsonl.zst"
CLOSE = "01796224581819928000.jsonl.zst"
MARKET, PAYOUT = (CLOSE, 2), (CLOSE, 3)


def receipt():
    paths = [
        p
        for p in sorted((ROOT / "segments").glob("*.jsonl.zst"))
        if p.name >= FIRST and int(p.name.split(".")[0]) < STOP
    ]
    (window,), _ = wire_windows(paths, expected_windows=1)
    assert (
        window["last_wire"]["received"] == utc(GAP)
        and window["first_data"]["segment"] == CLOSE
    )
    wire_audit = gap_audit(paths)
    assert wire_audit["global_gaps"] == 1 and wire_audit["suspect_count"] == 0
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP
        refs = [
            (p, i)
            for p, i in db.execute(
                """SELECT DISTINCT p.segment,p.body->>'$.row'
             FROM audit g JOIN audit p ON p.cid=g.cid AND p.cell=g.cell AND p.kind='eligible_print'
             AND p.at_ns<g.at_ns WHERE g.kind='censored' AND g.at_ns=?""",
                (GAP,),
            )
        ]
        wire, hashes = read_evidence(ROOT, [MARKET, PAYOUT, *refs])
        m, s = wire[MARKET], wire[PAYOUT]
        assert m["kind"] == "market" and m["closed"] and s["kind"] == "settlement"
        assert (
            m["slug"] == "cs2-forzer-lt-2026-12-02"
            and m["outcomes"][m["tokens"].index(m["winner_token"])] == "Lunacy Team"
        )
        assert all(
            m[k] == s[k]
            for k in (
                "condition_id",
                "winner_token",
                "recv_ns",
                "source_received_ms",
                "closed_ms",
            )
        )
        assert s["winning_asset_id"] == s["winner_token"]
        assert not db.execute(
            """SELECT 1 FROM audit WHERE kind IN ('outcome_conflict','payout_revoked')
            AND at_ns<? AND cid IN (SELECT cid FROM audit WHERE kind='censored' AND at_ns=?) LIMIT 1""",
            (STOP, OLD),
        ).fetchone()
        seen = {OLD: set(), GAP: set()}
        cells = {OLD: {}, GAP: {}}
        known_orders = 0
        final_cells = set()
        for gap, cid, cell, raw, placement, settled, stamp, segment in db.execute(
            """
            SELECT g.at_ns,g.cid,g.cell,g.body,p.body,s.body,s.at_ns,s.segment FROM audit g
            JOIN audit p ON p.cid=g.cid AND p.cell=g.cell AND p.kind='placed' AND p.at_ns<g.at_ns
            LEFT JOIN audit s ON s.cid=g.cid AND s.cell=g.cell AND s.kind='settled' AND s.at_ns<?
            WHERE g.kind='censored' AND g.at_ns IN (?,?) ORDER BY g.at_ns,g.cid,g.cell""",
            (STOP, OLD, GAP),
        ):
            assert (cid, cell) not in seen[gap]
            seen[gap].add((cid, cell))
            info, order = json.loads(raw), json.loads(placement)
            known = D(info["known_filled"])
            price = D(order["price"])
            size = D(order["shares"])
            assert 0 <= known < size
            row = cells[gap].setdefault(cell, Counter())
            row["orders"] += 1
            if gap == OLD:
                assert settled is not None
                paid = json.loads(settled)
                assert paid["uncertain"] and order["side"] == paid["winner"]
                assert D(paid["known_shares"]) == known and D(
                    paid["known_pnl"]
                ) == known * (1 - price)
                row.update(
                    shares_low=known,
                    shares_high=size,
                    pnl_low=known * (1 - price),
                    pnl_high=size * (1 - price),
                )
                known_orders += int(known > 0)
                if cid == s["condition_id"]:
                    assert (
                        stamp == s["recv_ns"]
                        and segment == CLOSE
                        and paid["closed_ms"] == s["closed_ms"]
                    )
                    assert paid["winner"] == s["winner_token"] and known == 0
                    final_cells.add(cell)
            else:
                assert (
                    settled is None
                    and info["reason"] == window["controls"][0]["reason"]
                )
                assert known == confirmed_shares(db, cid, cell, GAP, order, wire) == 0
                row.update(
                    known_cost=known * price, possible_extra_cost=(size - known) * price
                )
        assert len(final_cells) == 8 and known_orders == 1
        old_markets = {cid for cid, _ in seen[OLD]}
        new_markets = {cid for cid, _ in seen[GAP]}
        history = {
            cid
            for (cid,) in db.execute(
                "SELECT DISTINCT cid FROM audit WHERE kind='censored' AND at_ns<?",
                (GAP,),
            )
        }
        counts = db.execute(
            "SELECT kind,count(*),count(DISTINCT cid) FROM audit WHERE at_ns=? AND segment=? GROUP BY kind ORDER BY kind",
            (GAP, FIRST),
        ).fetchall()
        assert (
            counts == [("censored", 94, 19), ("gap", 292, 292)] and len(seen[GAP]) == 94
        )
        assert len(seen[OLD]) == 300 and len(old_markets) == 60
    hashes.update({p.name: sha256(p.read_bytes()).hexdigest() for p in paths})
    return dict(
        cutoff=utc(STOP),
        old_cells=cells[OLD],
        new_cells=cells[GAP],
        known_old_orders=known_orders,
        final_market=m["slug"],
        final_winner=m["winner_token"],
        venue_closed=utc(m["closed_ms"] * 10**6),
        gamma_received=utc(m["source_received_ms"] * 10**6),
        paid=utc(m["recv_ns"]),
        new_gap=window,
        wire_audit=wire_audit,
        books=books(paths[1:], {}, stop=STOP),
        ledger=counts,
        new_market_count=len(new_markets),
        prior_markets=len(history),
        overlap=len(new_markets & history),
        cumulative_markets=len(new_markets | history),
        source_sha256=hashes,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2, default=str))
