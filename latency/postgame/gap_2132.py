"""Reconcile order queues, books and subscription removals in the 21:32 UTC outage."""

from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .capture import read_segment
from .engine import BUDGET, CELLS
from .first_fill import ROOT, read_evidence, utc
from .gaps_1151 import wire_windows
from .gaps_1245 import confirmed_shares

GAP = 1796247172559466000
CUTOFF = 1796247637404000000
RECOVERY_END = 1796247720000000000
FIRST = "01796247150021855000.jsonl.zst"
SECOND = "01796247263975969000.jsonl.zst"


def books_through(paths):
    subscribed, seeded, first, ever_seen = set(), set(), set(), {}
    closed = {}
    initialized = False
    missing_at_cutoff = None
    full = None
    for p in paths:
        for i, r in enumerate(read_segment(p)):
            stamp, kind = r["recv_ns"], r["kind"]
            if stamp > CUTOFF and missing_at_cutoff is None:
                missing_at_cutoff = subscribed - seeded
                before = (len(subscribed), len(subscribed & seeded))
            if stamp > RECOVERY_END:
                continue
            if kind == "subscription":
                tokens = set(r["assets"])
                if r["operation"] == "subscribe":
                    subscribed.update(tokens)
                    if not initialized:
                        assert first.isdisjoint(tokens)
                        first.update(tokens)
                        initialized = len(tokens) < 128
                else:
                    assert r["operation"] == "unsubscribe"
                    subscribed.difference_update(tokens)
                    seeded.difference_update(tokens)
            elif kind == "book":
                token = r["asset_id"]
                ever_seen.setdefault(token, (r["condition_id"], stamp))
                seeded.add(token)
            elif kind == "market" and r["closed"] and r.get("winner_token"):
                for token in r["tokens"]:
                    closed[token] = (
                        r["condition_id"],
                        r["slug"],
                        r.get("closed_ms"),
                        r["source_received_ms"],
                        stamp,
                    )
                continue
            elif kind == "gap" and not r.get("condition_id"):
                raise ValueError("A second global gap needs a separate window")
            else:
                continue
            if initialized and full is None and subscribed and subscribed <= seeded:
                full = dict(
                    when=utc(stamp),
                    tokens=len(subscribed),
                    kind=kind,
                    segment=p.name,
                    row=i,
                )
    assert initialized and missing_at_cutoff is not None
    missing = sorted(missing_at_cutoff)
    recognized = {t: closed[t] for t in missing if t in closed}
    return dict(
        initial_tokens=len(first),
        initial_books_seen=len(first & ever_seen.keys()),
        last_initial_book=utc(max(ever_seen[t][1] for t in first & ever_seen.keys())),
        tokens_at_cutoff=before[0],
        seeded_at_cutoff=before[1],
        missing_tokens_at_cutoff=missing,
        missing_closed_by_followup=recognized,
        initial_missing_count=len(first - ever_seen.keys()),
        first_fully_seeded=full,
        cutoff_missing_later_booked=sorted(
            t for t in missing if t in ever_seen and ever_seen[t][1] > CUTOFF
        ),
        tokens_at_followup=len(subscribed),
        seeded_at_followup=len(subscribed & seeded),
    )


def late_outcomes(db, recovery, censored, first_book_time):
    closed = recovery["missing_closed_by_followup"]
    assert set(closed) == set(recovery["missing_tokens_at_cutoff"])
    assert not recovery["cutoff_missing_later_booked"]
    by_market = Counter(item[0] for item in closed.values())
    assert set(by_market.values()) == {2} and censored.isdisjoint(by_market)
    ids = sorted(by_market)
    info = {}
    groups = Counter()
    returned = Counter()
    for cid in ids:
        cid_records = {item for item in closed.values() if item[0] == cid}
        assert len(cid_records) == 1
        _, slug, official_ms, received_ms, booked = next(iter(cid_records))
        assert (
            GAP < official_ms * 10**6 < first_book_time
            and CUTOFF < received_ms * 10**6 <= booked <= RECOVERY_END
        )
        rows = db.execute(
            """SELECT s.cell,s.body,p.body,m.body->>'$.game',m.body->'$.orders',g.at_ns
            FROM audit s JOIN audit p USING(cid,cell) JOIN markets m USING(cid)
            LEFT JOIN audit g ON (g.cid,g.cell)=(s.cid,s.cell) AND g.kind='censored'
            WHERE s.cid=? AND s.at_ns=? AND s.kind='settled' AND p.kind='placed'
            ORDER BY s.cell""",
            (cid, booked),
        ).fetchall()
        assert rows and len(rows) == len({row[0] for row in rows})
        for cell, sb, pb, game, ob, earlier_gap in rows:
            settlement, placement, position = (
                json.loads(sb),
                json.loads(pb),
                json.loads(ob)[cell],
            )
            assert (
                settlement["winner"] == placement["side"]
                and settlement["closed_ms"] == official_ms
            )
            assert D(settlement["known_pnl"]) == D(settlement["known_shares"]) == 0
            assert position["settled_ns"] == booked and D(
                position["held_at_payment"]
            ) == D(position["cash_paid"])
            if earlier_gap is None:
                ended = db.execute(
                    """SELECT body->>'$.reason',body->>'$.filled' FROM audit
                    WHERE cid=? AND cell=? AND kind='order_end' AND at_ns<?""",
                    (cid, cell, booked),
                ).fetchall()
                assert (
                    len(ended) == 1
                    and ended[0][0] == "bid_exit"
                    and D(ended[0][1]) == 0
                )
            groups[
                utc(earlier_gap) if earlier_gap is not None else "previously_ended"
            ] += 1
            returned[cell] += D(position["cash_paid"])
        info[cid] = dict(
            slug=slug,
            event=game,
            closed_utc=utc(official_ms * 10**6),
            gamma_utc=utc(received_ms * 10**6),
            booked_utc=utc(booked),
            cells=len(rows),
        )
    return dict(
        markets=info,
        events=len({v["event"] for v in info.values()}),
        settled_by_origin=groups,
        returned=returned,
    )


def report():
    folder = ROOT / "segments"
    later = sorted(
        p
        for p in folder.glob("*.jsonl.zst")
        if p.name >= SECOND and int(p.name.split(".")[0]) <= RECOVERY_END
    )
    assert later[0].name == SECOND and int(later[-1].name.split(".")[0]) > CUTOFF
    (window,), first_book_time = wire_windows([folder / FIRST, later[0]], 1)
    assert window["last_wire"]["received"] == utc(GAP)
    recovery = books_through(later)
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert (
            db.execute("SELECT max(through) FROM segments").fetchone()[0]
            >= RECOVERY_END
        )
        effects = db.execute(
            """SELECT g.cid,g.cell,g.kind,g.body,p.body FROM audit g JOIN audit p USING(cid,cell)
                WHERE g.at_ns=? AND g.segment=? AND g.kind IN ('censored','order_end') AND p.kind='placed'
                AND p.at_ns<g.at_ns ORDER BY g.cid,g.cell""",
            (GAP, FIRST),
        ).fetchall()
        assert len(effects) == len({(c, k) for c, k, *_ in effects})
        refs = {
            (seg, idx)
            for cid, cell, *_ in effects
            for seg, idx in db.execute(
                """SELECT segment,body->>'$.row' FROM audit WHERE kind='eligible_print'
                                              AND cid=? AND cell=? AND at_ns<?""",
                (cid, cell, GAP),
            )
        }
        raw, hashes = read_evidence(ROOT, sorted(refs))
        marks = db.execute(
            "SELECT count(DISTINCT cid) FROM audit WHERE kind='gap' AND at_ns=?", (GAP,)
        ).fetchone()[0]
        cells, censored, bought = {k: Counter() for k in CELLS}, set(), {}
        for cid, cell, kind, event, placed in effects:
            e, p = json.loads(event), json.loads(placed)
            qty = confirmed_shares(db, cid, cell, GAP, p, raw)
            if kind == "censored":
                assert (
                    D(e["known_filled"]) == qty == 0
                    and e["reason"] == window["controls"][0]["reason"]
                )
                censored.add(cid)
                cells[cell].update(
                    unknown_orders=1,
                    held=BUDGET,
                    possible_cost=D(p["price"]) * D(p["shares"]),
                )
            else:
                assert e["reason"] == "fully_filled_before_gap" and D(
                    e["filled"]
                ) == qty == D(p["shares"])
                assert D(e["released"]) == BUDGET - qty * D(p["price"])
                cells[cell].update(
                    already_full=1, shares=qty, released=D(e["released"])
                )
                bought.setdefault(cid, {})[cell] = str(qty)
        previous = {
            c
            for (c,) in db.execute(
                "SELECT DISTINCT cid FROM audit WHERE kind='censored' AND at_ns<?",
                (GAP,),
            )
        }
        remaining = {
            utc(t): [n, markets]
            for t, n, markets in db.execute(
                """
                SELECT g.at_ns,count(*),count(DISTINCT g.cid) FROM audit g
                WHERE g.kind='censored' AND g.at_ns<=? AND NOT EXISTS(SELECT 1 FROM audit s
                WHERE (s.cid,s.cell)=(g.cid,g.cell) AND s.kind='settled' AND s.at_ns<=?) GROUP BY g.at_ns
            """,
                (CUTOFF, CUTOFF),
            )
        }
        late = late_outcomes(db, recovery, censored, first_book_time)
        losses = db.execute(
            """SELECT count(*) FROM audit WHERE kind='settled' AND at_ns<=?
                              AND CAST(body->>'$.known_pnl' AS REAL)<0""",
            (CUTOFF,),
        ).fetchone()[0]
    hashes.update(
        {p.name: sha256(p.read_bytes()).hexdigest() for p in [folder / FIRST, *later]}
    )
    return dict(
        window=window,
        recovery=recovery,
        source_sha256=hashes,
        at=utc(CUTOFF),
        followup=utc(RECOVERY_END),
        affected_markers=marks,
        previous_censored=len(previous),
        censored=len(censored),
        previously_censored=sorted(censored & previous),
        total_censored=len(censored | previous),
        cells=cells,
        full_markets=bought,
        confirmed_losses=losses,
        remaining=remaining,
        later_confirmed_outcomes=late,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(
            json.dumps(
                report(), ensure_ascii=False, sort_keys=True, indent=2, default=str
            )
        )
