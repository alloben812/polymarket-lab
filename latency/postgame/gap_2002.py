"""Check the 20:02 sports interruption and its settlements through 20:08:36 UTC."""

from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .engine import BUDGET
from .first_fill import ROOT, read_evidence, utc
from .gap_1440 import books
from .gaps_1151 import wire_windows

GAP = 1796241745781392000
PAY = 1796241860149881000
END = 1796242116000000000
COHORTS = (1796158193756184000, 1796232140269853000, 1796241219269964000, GAP)
FILES = (
    "01796241720051433000.jsonl.zst",
    "01796241836753693000.jsonl.zst",
    "01796241840028232000.jsonl.zst",
)


def report():
    paths = [ROOT / "segments" / name for name in FILES]
    (window,), _ = wire_windows(paths, expected_windows=1)
    assert window["last_wire"]["received"] == utc(GAP)
    pairs = books(paths[1:], {}, stop=END)
    wire, _ = read_evidence(ROOT, [(FILES[2], i) for i in range(21077, 21083)])
    funds = Counter()
    settlements = {}
    retired = set()
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= END
        placed = db.execute(
            """SELECT c.cid,c.cell,c.body,p.body FROM audit c JOIN audit p USING(cid,cell)
               WHERE c.at_ns=? AND c.kind='censored' AND p.kind='placed' AND p.at_ns<c.at_ns
               ORDER BY c.cid,c.cell""",
            (GAP,),
        ).fetchall()
        assert len(placed) == len({(cid, cell) for cid, cell, *_ in placed})
        markets = {cid for cid, *_ in placed}
        missed = Counter()
        for cid in sorted(markets):
            skipped = db.execute(
                "SELECT cell,body->>'$.reason' FROM audit WHERE cid=? AND kind='not_placed' AND at_ns<=?",
                (cid, GAP),
            )
            for cell, why in skipped:
                assert why == "capital"
                missed[cell] += 1
        new = {}
        for cid, cell, c, p in placed:
            assert Decimal(json.loads(c)["known_filled"]) == 0
            assert json.loads(c)["reason"] == window["controls"][0]["reason"]
            funds[cell] += BUDGET
            new.setdefault(cid, {})[cell] = json.loads(p)["shares"]
        assert not db.execute(
            "SELECT 1 FROM audit WHERE kind='order_end' AND at_ns=? LIMIT 1", (GAP,)
        ).fetchone()
        previous = {
            r[0]
            for r in db.execute(
                "SELECT DISTINCT cid FROM audit WHERE kind='censored' AND at_ns<?",
                (GAP,),
            )
        }
        returns = Counter()
        for i in range(21077, 21083, 2):
            m, s = wire[FILES[2], i], wire[FILES[2], i + 1]
            cid = m["condition_id"]
            assert m["kind"] == "market" and m["closed"] and s["kind"] == "settlement"
            assert (
                s["condition_id"],
                s["winner_token"],
                s["closed_ms"],
                s["recv_ns"],
            ) == (cid, m["winner_token"], m["closed_ms"], PAY)
            retired.update(m["tokens"])
            rows = db.execute(
                """SELECT s.cell,s.body,g.at_ns,p.body FROM audit s JOIN audit g USING(cid,cell)
                   JOIN audit p USING(cid,cell) WHERE s.kind='settled' AND s.at_ns=? AND s.cid=?
                   AND g.kind='censored' AND p.kind='placed' AND p.at_ns<g.at_ns AND g.at_ns<s.at_ns
                   ORDER BY s.cell""",
                (PAY, cid),
            ).fetchall()
            assert rows and len(rows) == len({r[0] for r in rows})
            assert len({r[2] for r in rows}) == 1
            positions = json.loads(
                db.execute(
                    "SELECT body->'$.orders' FROM markets WHERE cid=?", (cid,)
                ).fetchone()[0]
            )
            for cell, body, group, order in rows:
                payout = json.loads(body)
                assert (
                    payout["winner"] == m["winner_token"] == json.loads(order)["side"]
                )
                assert (
                    payout["uncertain"]
                    and Decimal(payout["known_shares"])
                    == Decimal(payout["known_pnl"])
                    == 0
                )
                position = positions[cell]
                assert position["settled_ns"] == PAY
                assert (
                    Decimal(position["held_at_payment"])
                    == Decimal(position["cash_paid"])
                    == BUDGET
                )
                returns[cell] += BUDGET
            settlements[m["slug"]] = dict(
                cohort=utc(group),
                cells=[r[0] for r in rows],
                source_rows=[i, i + 1],
                winner=m["outcomes"][m["tokens"].index(m["winner_token"])],
                official_close=utc(m["closed_ms"] * 10**6),
                gamma_received=utc(m["source_received_ms"] * 10**6),
            )
        assert retired == set(pairs["missing_initial_tokens"])
        assert db.execute(
            "SELECT count(*) FROM audit WHERE kind='settled' AND at_ns=?", (PAY,)
        ).fetchone()[0] == sum(len(m["cells"]) for m in settlements.values())
        pending = {}
        for tick in COHORTS:
            pending[utc(tick)] = db.execute(
                """SELECT count(*), count(DISTINCT g.cid) FROM audit g WHERE g.kind='censored'
                   AND g.at_ns=? AND NOT EXISTS (SELECT 1 FROM audit s WHERE (s.cid,s.cell)=(g.cid,g.cell)
                   AND s.kind='settled' AND s.at_ns<=?)""",
                (tick, END),
            ).fetchone()
        open_buys = """SELECT DISTINCT p.cid,p.cell FROM audit p WHERE p.kind='eligible_print'
                       AND p.at_ns<=? AND CAST(p.body->>'$.fill' AS REAL)>0 AND NOT EXISTS
                       (SELECT 1 FROM audit s WHERE (s.cid,s.cell)=(p.cid,p.cell)
                        AND s.kind='settled' AND s.at_ns<=?)"""
        bought = set(db.execute(open_buys, (END, END)))
        before = COHORTS[2]
        assert bought == set(db.execute(open_buys, (before, before)))
        losses = db.execute(
            "SELECT count(*) FROM audit WHERE kind='settled' AND at_ns<=? AND CAST(body->>'$.known_pnl' AS REAL)<0",
            (END,),
        ).fetchone()[0]
        marked = db.execute(
            "SELECT count(DISTINCT cid) FROM audit WHERE kind='gap' AND at_ns=?", (GAP,)
        ).fetchone()[0]
    return dict(
        window=window,
        recovery=pairs,
        cutoff=utc(END),
        new_orders=new,
        skipped_for_capital=missed,
        reserve_already_held=funds,
        earlier_censored_markets=len(previous),
        overlap=sorted(markets & previous),
        total_censored_markets=len(previous | markets),
        gap_markers=marked,
        settled_at=utc(PAY),
        settlements=settlements,
        reserve_released=returns,
        cohort_pending_orders_markets=pending,
        confirmed_open_positions=len(bought),
        confirmed_open_markets=len({c for c, _ in bought}),
        confirmed_losses=losses,
        sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in paths},
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(
            json.dumps(
                report(), default=str, ensure_ascii=False, sort_keys=True, indent=2
            )
        )
