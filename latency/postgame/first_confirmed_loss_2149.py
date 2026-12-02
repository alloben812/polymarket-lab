"""Verify the first negative settlement on known sports paper fills, including account totals."""

from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .engine import BUDGET, CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc
from .settlements_1036 import confirmed_shares

CID = "0xa22e3096d06d37da21eaca1f991cdc2e9e2f9d3fda9c17d819baf09e226d299d"
PAY = 1796248153802331000
ENTRY_FILE = "01796246430003928000.jsonl.zst"
REFS = [
    (ENTRY_FILE, 16978),
    (ENTRY_FILE, 63756),
    (ENTRY_FILE, 66174),
    ("01796247720079634000.jsonl.zst", 23689),
    ("01796248140043982000.jsonl.zst", 35690),
    ("01796248140043982000.jsonl.zst", 35691),
]
NAME_FILE = DATA / "sources/1796245775685/manifest.json"


def account_totals(db):
    totals = {
        c: dict(
            before=D(0),
            prior_wins=0,
            prior_losses=0,
            batch_other=D(0),
            loss_this_market=D(0),
            after=D(0),
            wins=0,
            losses=0,
        )
        for c in CELLS
    }
    seen = set()
    for t, cid, cell, body in db.execute(
        "SELECT at_ns,cid,cell,body FROM audit WHERE kind='settled' AND at_ns<=? ORDER BY at_ns,seq",
        (PAY,),
    ):
        assert (cid, cell) not in seen
        seen.add((cid, cell))
        s = json.loads(body)
        qty, net = D(s["known_shares"]), D(s["known_pnl"])
        assert qty >= 0 and (qty > 0 or net == 0)
        q = totals[cell]
        if t < PAY:
            q["before"] += net
            q["prior_wins"] += net > 0
            q["prior_losses"] += net < 0
        else:
            assert net >= 0 or cid == CID
            q["loss_this_market" if cid == CID else "batch_other"] += net
        q["after"] += net
        q["wins"] += net > 0
        q["losses"] += net < 0
    assert all(
        v["prior_losses"] == 0
        and v["before"] + v["batch_other"] + v["loss_this_market"] == v["after"]
        for v in totals.values()
    )
    assert not db.execute(
        "SELECT 1 FROM audit WHERE kind='payout_revoked' AND at_ns<=? LIMIT 1", (PAY,)
    ).fetchone()
    return totals


def report():
    raw_name = NAME_FILE.read_bytes()
    (item,) = [m for m in json.loads(raw_name)["markets"] if m["condition_id"] == CID]
    with transfer_lock(DATA):
        wire, hashes = read_evidence(ROOT, REFS)
    book, trade, exit_book, ws, m, pay = [wire[r] for r in REFS]
    assert all(r["condition_id"] == CID for r in (book, trade, exit_book, ws, m, pay))
    yes, no = m["tokens"]
    assert m["slug"] == item["slug"] and m["outcomes"] == ["Yes", "No"] and m["closed"]
    assert (
        ws["kind"] == "market_resolved"
        and pay["kind"] == "settlement"
        and ws["winner_token"] == m["winner_token"] == pay["winner_token"] == yes
    )
    assert pay["recv_ns"] == m["recv_ns"] == PAY and pay["closed_ms"] == m["closed_ms"]
    assert (
        book["asset_id"] == exit_book["asset_id"] == no
        and trade["asset_id"] == yes
        and trade["side"] == "BUY"
    )
    assert D(exit_book["best_bid"]) < D("0.95")
    with closing(
        sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT max(through) FROM segments").fetchone()[0] >= PAY
        events = audit_rows(db, CID, PAY + 1)
        assert not {r["kind"] for r in events} & {
            "late_official_close",
            "payout_revoked",
            "outcome_conflict",
            "censored",
        }
        (signal,) = [r for r in events if r["kind"] == "signal"]
        assert signal["body"]["side"] == no and signal["body"]["alive"]
        orders = json.loads(
            db.execute(
                "SELECT body->'$.orders' FROM markets WHERE cid=?", (CID,)
            ).fetchone()[0]
        )
        cells = {}
        for cell in sorted(CELLS):
            hist = {r["kind"]: r for r in events if r["cell"] == cell}
            if "placed" not in hist:
                assert (
                    hist["not_placed"]["body"]["reason"] == "capital"
                    and cell not in orders
                )
                cells[cell] = dict(skipped="capital")
                continue
            placed, ended, settled = (
                hist[k] for k in ("placed", "order_end", "settled")
            )
            p, e, s = (r["body"] for r in (placed, ended, settled))
            assert (
                tuple(p["source"]) == REFS[0] and p["last_book_ns"] == book["recv_ns"]
            )
            assert (
                p["bid"] == D(book["best_bid"]) * 10000
                and p["ask"] == D(book["best_ask"]) * 10000
            )
            assert (
                placed["at"] == signal["at"] + 10**9
                and p["side"] == no
                and D(p["ahead"]) == 0
            )
            prints = [
                r for r in events if r["cell"] == cell and r["kind"] == "eligible_print"
            ]
            assert (
                len(prints) == 1
                and (prints[0]["segment"], prints[0]["body"]["row"]) == REFS[1]
            )
            bought = confirmed_shares(prints, wire, m, placed, ended["at"])
            limit = D(p["price"])
            cost = bought * limit
            dust = BUDGET - cost
            assert 1 - D(trade["price"]) < limit and bought == D(p["shares"]) == D(
                e["filled"]
            ) == D(s["known_shares"])
            assert (
                e["reason"] == "bid_exit"
                and ended["at"] == exit_book["recv_ns"] + 10**9
                and D(e["released"]) == dust
            )
            assert (
                s["winner"] == yes and not s["uncertain"] and D(s["known_pnl"]) == -cost
            )
            o = orders[cell]
            assert (
                o["settled_ns"] == PAY
                and D(o["held_at_payment"]) == cost
                and D(o["cash_paid"]) == 0
            )
            cells[cell] = dict(
                placed=utc(placed["at"]),
                ended=utc(ended["at"]),
                limit=limit,
                shares=bought,
                cost=cost,
                returned_dust=dust,
                payout=D(o["cash_paid"]),
                net=-cost,
                full_wins_to_offset_one_loss=cost / (bought * (1 - limit)),
            )
        totals = account_totals(db)
    hashes[NAME_FILE.name] = sha256(raw_name).hexdigest()
    return dict(
        cid=CID,
        question=item["question"],
        hashes=hashes,
        book=dict(
            utc=utc(book["recv_ns"]),
            side="NO",
            bid=book["best_bid"],
            ask=book["best_ask"],
        ),
        signal=utc(signal["at"]),
        trade=dict(
            utc=utc(trade["recv_ns"]),
            venue=utc(trade["venue_ms"] * 10**6),
            side="BUY YES",
            price=trade["price"],
            volume=trade["size"],
            equivalent_no=1 - D(trade["price"]),
        ),
        adverse_book=dict(
            utc=utc(exit_book["recv_ns"]),
            bid=exit_book["best_bid"],
            ask=exit_book["best_ask"],
        ),
        official_close=utc(m["closed_ms"] * 10**6),
        ws_result=utc(ws["recv_ns"]),
        gamma_result=utc(m["source_received_ms"] * 10**6),
        payment=utc(PAY),
        official_winner="YES",
        cells=cells,
        account_totals=totals,
    )


if __name__ == "__main__":
    print(
        json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2, default=str)
    )
