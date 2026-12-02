"""Replay the December 2 19:53 UTC interruption and bound the affected sports orders."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .capture import gap_audit
from .engine import BUDGET, CELLS
from .first_fill import ROOT, read_evidence, utc
from .gap_1440 import books
from .gaps_1151 import wire_windows
from .gaps_1245 import confirmed_shares

GAP = 1796241219269964000
FIRST = "01796241210005546000.jsonl.zst"
RECOVERY = "01796241311176311000.jsonl.zst"
LAST = "01796241390002736000.jsonl.zst"
WS_WINNER = ("01796241150006630000.jsonl.zst", 18176)
CLOSED_MARKET = (LAST, 38474)
SETTLEMENT = (LAST, 38475)
RETIREMENT = (LAST, 38518)
EARLIER = (1796158193756184000, 1796232140269853000)


def report():
    folder = ROOT / "segments"
    paths = sorted(p for p in folder.glob("*.jsonl.zst") if FIRST <= p.name <= LAST)
    assert (
        paths[0].name == FIRST and paths[1].name == RECOVERY and paths[-1].name == LAST
    )
    (window,), _ = wire_windows(paths, expected_windows=1)
    audit = gap_audit(paths)
    assert window["last_wire"]["received"] == utc(GAP) and not audit["suspect_count"]
    assert len(window["controls"]) == audit["global_gaps"] == 1
    reason = window["controls"][0]["reason"]
    through = audit["last_wire_ns"]
    recovery = books(paths[1:], {}, stop=through + 1)
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= through
        effects = db.execute(
            """SELECT g.cid,g.cell,g.kind,g.body,p.body FROM audit g JOIN audit p
             ON p.cid=g.cid AND p.cell=g.cell AND p.kind='placed' AND p.at_ns<g.at_ns
             WHERE g.at_ns=? AND g.segment=? AND g.kind IN ('censored','order_end')
             ORDER BY g.cid,g.cell""",
            (GAP, FIRST),
        ).fetchall()
        assert len(effects) == len({(c, k) for c, k, *_ in effects})
        refs = {
            (seg, i)
            for c, k, *_ in effects
            for seg, i in db.execute(
                """SELECT segment,body->>'$.row' FROM audit WHERE kind='eligible_print' AND cid=? AND cell=?
               AND at_ns<?""",
                (c, k, GAP),
            )
        }
        wire, hashes = read_evidence(
            ROOT, [*sorted(refs), WS_WINNER, CLOSED_MARKET, SETTLEMENT, RETIREMENT]
        )
        ws, market, payout, retired = (
            wire[k] for k in (WS_WINNER, CLOSED_MARKET, SETTLEMENT, RETIREMENT)
        )
        assert (ws["kind"], market["kind"], payout["kind"], retired["kind"]) == (
            "market_resolved",
            "market",
            "settlement",
            "subscription",
        )
        assert market["condition_id"] == ws["condition_id"] == payout["condition_id"]
        assert market["winner_token"] == ws["winner_token"] == payout["winner_token"]
        assert (
            market["closed"]
            and market["closed_ms"] == payout["closed_ms"]
            and market["closed_ms"] * 10**6 < ws["recv_ns"] < GAP
        )
        assert retired["operation"] == "unsubscribe" and set(retired["assets"]) == set(
            market["tokens"]
        ) == set(recovery["missing_initial_tokens"])
        assert recovery["first_fully_seeded_current_subscriptions"]["when"] == utc(
            retired["recv_ns"]
        )
        assert not db.execute(
            "SELECT 1 FROM audit WHERE cid=? AND kind='gap' AND at_ns=?",
            (market["condition_id"], GAP),
        ).fetchone()
        rows = {k: Counter() for k in CELLS}
        full = defaultdict(dict)
        censored = set()
        for cid, cell, kind, body, placed in effects:
            order, e = json.loads(placed), json.loads(body)
            size, price = D(order["shares"]), D(order["price"])
            qty = confirmed_shares(db, cid, cell, GAP, order, wire)
            row = rows[cell]
            if kind == "censored":
                assert e["reason"] == reason and D(e["known_filled"]) == qty == 0
                censored.add(cid)
                row.update(
                    lost_queue=1, reserved=BUDGET, maximum_extra_cost=price * size
                )
            else:
                assert (
                    e["reason"] == "fully_filled_before_gap"
                    and size == D(e["filled"]) == qty
                )
                assert D(e["released"]) == BUDGET - price * size
                row.update(
                    full_orders=1,
                    full_shares=qty,
                    full_cost=price * qty,
                    released=D(e["released"]),
                )
                full[cid][cell] = str(qty)
        previous = {
            c
            for (c,) in db.execute(
                "SELECT DISTINCT cid FROM audit WHERE kind='censored' AND at_ns<?",
                (GAP,),
            )
        }
        peak_before = db.execute(
            """SELECT at_ns,count(*),count(DISTINCT cid) FROM audit
             WHERE kind='censored' AND at_ns<? GROUP BY at_ns ORDER BY count(*) DESC,at_ns LIMIT 1""",
            (GAP,),
        ).fetchone()
        newly_settled = db.execute(
            """SELECT count(*) FROM audit s JOIN audit g USING(cid,cell)
             WHERE g.kind='censored' AND g.at_ns=? AND s.kind='settled' AND s.at_ns BETWEEN g.at_ns AND ?""",
            (GAP, through),
        ).fetchone()[0]
        old = {}
        for tick in EARLIER:
            cohort = db.execute(
                """SELECT g.cid,g.cell,EXISTS(SELECT 1 FROM audit s WHERE s.cid=g.cid
                  AND s.cell=g.cell AND s.kind='settled' AND s.at_ns>=g.at_ns AND s.at_ns<=?)
                  FROM audit g WHERE g.kind='censored' AND g.at_ns=?""",
                (GAP, tick),
            ).fetchall()
            pending = [(c, k) for c, k, paid in cohort if not paid]
            old[utc(tick)] = dict(
                pending_orders=len(pending),
                pending_markets=len({c for c, _ in pending}),
                shared_markets=len(censored & {c for c, _, _ in cohort}),
            )
        marks = db.execute(
            "SELECT count(DISTINCT cid) FROM audit WHERE kind='gap' AND at_ns=? AND segment=? AND body->>'$.reason'=?",
            (GAP, FIRST, reason),
        ).fetchone()[0]
        losses = db.execute(
            "SELECT count(*) FROM audit WHERE kind='settled' AND at_ns<=? AND CAST(body->>'$.known_pnl' AS REAL)<0",
            (GAP,),
        ).fetchone()[0]
        known_elsewhere = {}
        pending_prints = db.execute(
            """SELECT p.cid,p.cell,p.body->>'$.fill' FROM audit p WHERE p.kind='eligible_print'
             AND p.at_ns<=? AND CAST(p.body->>'$.fill' AS REAL)>0 AND NOT EXISTS(SELECT 1 FROM audit s
             WHERE s.kind='settled' AND s.at_ns<=? AND s.cid=p.cid AND s.cell=p.cell)""",
            (GAP, GAP),
        )
        for cid, cell, fill in pending_prints:
            if cell not in full.get(cid, {}):
                other = known_elsewhere.setdefault(cid, Counter())
                other[cell] += D(fill)
    hashes.update({p.name: sha256(p.read_bytes()).hexdigest() for p in paths})
    return dict(
        window=window,
        recovery=recovery,
        through=utc(through),
        source_sha256=hashes,
        no_initial_book=dict(
            cid=market["condition_id"],
            slug=market["slug"],
            winner=market["outcomes"][market["tokens"].index(market["winner_token"])],
            official_close=utc(market["closed_ms"] * 10**6),
            ws=utc(ws["recv_ns"]),
            gamma=utc(market["source_received_ms"] * 10**6),
            retired=utc(retired["recv_ns"]),
            source_rows=[WS_WINNER, CLOSED_MARKET, SETTLEMENT, RETIREMENT],
        ),
        sources_of_prints=sorted(refs),
        book_gap_marks=marks,
        fully_bought=full,
        elsewhere_held_shares=known_elsewhere,
        cells=rows,
        censored_markets=len(censored),
        previous_censored=len(previous),
        largest_prior_order_count=dict(
            at=utc(peak_before[0]), orders=peak_before[1], markets=peak_before[2]
        ),
        newly_settled_through_recovery_cutoff=newly_settled,
        prior_overlap=len(previous & censored),
        union=len(previous | censored),
        full_market_overlap=len(censored & full.keys()),
        older_cohorts=old,
        negative_known_settlements=losses,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), indent=2, sort_keys=True, default=str))
