"""Verify the 2 December 12:45 and 12:46 UTC sports wire interruptions through 12:54."""

from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from .capture import gap_audit, read_segment
from .engine import CELLS
from .first_fill import ROOT, read_evidence, utc
from .gaps_1151 import wire_windows


START, STOP = 1796215140000000000, 1796216040000000000
FILES = [
    s + ".jsonl.zst"
    for s in (
        "01796215530003478000",
        "01796215599492579000",
        "01796215705610798000",
        "01796215710406696000",
    )
]
PRINTS = [
    ("01796208210003234000.jsonl.zst", 1534),
    ("01796212230000405000.jsonl.zst", 30495),
]


def reseed(paths):
    requested, books = set(), {}
    for path in paths:
        for r in read_segment(path):
            if r["kind"] == "subscription":
                assert r["operation"] == "subscribe"
                requested.update(r["assets"])
            elif r["kind"] == "book":
                books.setdefault(r["asset_id"], (r["condition_id"], r["recv_ns"]))
    assert set(books) <= requested
    pairs = Counter(cid for cid, _ in books.values())
    assert set(pairs.values()) == {2}
    return dict(
        requested_tokens=len(requested),
        tokens_with_book=len(books),
        complete_pairs=len(pairs),
        last_initial_book=utc(max(t for _, t in books.values())),
    )


def confirmed_shares(db, cid, cell, stamp, order, wire):
    size, price = D(order["shares"]), D(order["price"])
    total = D(0)
    for sg, tick, body in db.execute(
        """SELECT segment,at_ns,body FROM audit WHERE cid=? AND cell=?
           AND kind='eligible_print' AND at_ns<? ORDER BY at_ns,seq""",
        (cid, cell, stamp),
    ):
        trade = json.loads(body)
        raw_trade = wire[sg, trade["row"]]
        level = (
            D(raw_trade["price"])
            if raw_trade["asset_id"] == order["side"]
            else 1 - D(raw_trade["price"])
        )
        assert (
            raw_trade["kind"] == "last_trade_price" and raw_trade["condition_id"] == cid
        )
        assert raw_trade["asset_id"] == trade["token"] and raw_trade["recv_ns"] == tick
        assert (
            raw_trade["side"]
            == trade["side"]
            == ("SELL" if raw_trade["asset_id"] == order["side"] else "BUY")
        )
        assert D(trade["level"]) / 10000 == level <= price
        assert D(trade["volume"]) == D(raw_trade["size"])
        fill = min(
            size - total,
            max(D(0), D(raw_trade["size"]) - D(trade["ahead_before"])),
        )
        assert D(trade["fill"]) == fill
        total += fill
    return total


def report():
    paths = [ROOT / "segments" / name for name in FILES]
    windows, _ = wire_windows(paths)
    order_audit = gap_audit(paths)
    assert order_audit["suspect_count"] == 0 and order_audit["global_gaps"] == 2
    refs = PRINTS + [(FILES[2], i) for i in (4, 5, 6, 7)]
    wire, hashes = read_evidence(ROOT, refs)
    hashes.update({p.name: sha256(p.read_bytes()).hexdigest() for p in paths})
    official = {}
    for i in (4, 6):
        market, paid = wire[FILES[2], i], wire[FILES[2], i + 1]
        assert (
            market["kind"] == "market"
            and paid["kind"] == "settlement"
            and market["closed"]
        )
        assert all(
            market[k] == paid[k]
            for k in (
                "condition_id",
                "winner_token",
                "recv_ns",
                "closed_ms",
                "source_received_ms",
            )
        )
        official[market["condition_id"]] = market
    cells = {cell: Counter() for cell in CELLS}
    current, partial, full, payments, markers = set(), {}, {}, [], []
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP
        prior = {
            cid
            for (cid,) in db.execute(
                "SELECT DISTINCT cid FROM audit WHERE kind='censored' AND at_ns<?",
                (START,),
            )
        }
        ledger = list(
            db.execute(
                """SELECT at_ns,segment,count(*),count(DISTINCT cid) FROM audit
               WHERE kind='gap' AND at_ns>=? AND at_ns<? GROUP BY 1,2 ORDER BY 1""",
                (START, STOP),
            )
        )
        assert len(ledger) == len(windows)
        seen = set()
        for (stamp, seg, n, market_count), w in zip(ledger, windows):
            assert n == market_count and utc(stamp) == w["last_wire"]["received"]
            assert w["controls"][0]["segment"] == seg and len(w["controls"]) == 1
            reason = w["controls"][0]["reason"]
            unknown = set()
            changed = 0
            for cid, cell, kind, raw, placement in db.execute(
                """SELECT g.cid,g.cell,g.kind,g.body,p.body FROM audit g JOIN audit p
                   ON g.cid=p.cid AND g.cell=p.cell AND p.kind='placed' AND p.at_ns<g.at_ns
                   WHERE g.at_ns=? AND g.segment=? AND g.kind IN ('censored','order_end')
                   ORDER BY g.cid,g.cell""",
                (stamp, seg),
            ):
                key = (cid, cell)
                assert key not in seen
                seen.add(key)
                b, p = json.loads(raw), json.loads(placement)
                size, price = D(p["shares"]), D(p["price"])
                q = D(b["known_filled"] if kind == "censored" else b["filled"])
                assert confirmed_shares(db, cid, cell, stamp, p, wire) == q
                if kind == "censored":
                    assert b["reason"] == reason and 0 <= q < size
                    cells[cell].update(
                        unknown=1,
                        known_cost=q * price,
                        max_extra_cost=(size - q) * price,
                    )
                    unknown.add(cid)
                    changed += 1
                    if q:
                        partial.setdefault(cid, {})[cell] = q
                else:
                    assert b["reason"] == "fully_filled_before_gap" and q == size
                    cells[cell]["fully_bought"] += 1
                    full.setdefault(cid, {})[cell] = q
            current.update(unknown)
            markers.append(
                dict(
                    ledger_markets=market_count,
                    new_unknown_orders=changed,
                    new_unknown_markets=len(unknown),
                )
            )
        for cid, cell, raw, placement, kind, stamp, seg in db.execute(
            """SELECT s.cid,s.cell,s.body,p.body,g.kind,s.at_ns,s.segment FROM audit s
               JOIN audit g ON g.cid=s.cid AND g.cell=s.cell AND
                 (g.kind='censored' OR (g.kind='order_end' AND g.body->>'$.reason'='fully_filled_before_gap'))
               JOIN audit p ON p.cid=s.cid AND p.cell=s.cell AND p.kind='placed'
               WHERE g.at_ns>=? AND g.at_ns<? AND s.kind='settled' AND s.at_ns>=g.at_ns AND s.at_ns<?
               ORDER BY s.cid,s.cell""",
            (START, STOP, STOP),
        ):
            m, paid, order = official[cid], json.loads(raw), json.loads(placement)
            assert seg == FILES[2] and stamp == m["recv_ns"]
            assert (
                order["side"] == paid["winner"] == m["winner_token"]
                and paid["closed_ms"] == m["closed_ms"]
            )
            assert paid["uncertain"] == (kind == "censored")
            known = D(paid["known_shares"])
            assert known == (full if kind == "order_end" else partial).get(cid, {}).get(
                cell, D(0)
            )
            assert D(paid["known_pnl"]) == (1 - D(order["price"])) * known
            payments.append(
                dict(
                    market=m["slug"],
                    cell=cell,
                    booked=utc(stamp),
                    uncertain=paid["uncertain"],
                    shares=known,
                    pnl=paid["known_pnl"],
                )
            )
        assert not db.execute(
            """SELECT 1 FROM audit WHERE kind IN ('payout_revoked','outcome_conflict')
            AND at_ns>=? AND at_ns<? LIMIT 1""",
            (START, STOP),
        ).fetchone()
    return dict(
        start=utc(START),
        stop_exclusive=utc(STOP),
        windows=windows,
        audit=order_audit,
        reseeds=[reseed(paths[1:2]), reseed(paths[2:])],
        per_gap=markers,
        scenarios=cells,
        previous_markets=len(prior),
        affected_markets=len(current),
        overlap=len(prior & current),
        total_markets=len(prior | current),
        partial=partial,
        full=full,
        payments=payments,
        source_sha256=hashes,
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, default=str))
