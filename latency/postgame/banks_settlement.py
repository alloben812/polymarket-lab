"""Compare the eight pre-outcome Banks positions with the official outcome and paper settlement."""

from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .banks_eight import META
from .capture import ROOT
from .engine import CELLS
from .first_fill import audit_rows, read_evidence, utc
from .vasilev_queue import check


PRIOR = Path(__file__).with_name("banks-eight-20261201T1436.json")
WS = ("01796142330005494000.jsonl.zst", 42200)
GAMMA = ("01796142450045925000.jsonl.zst", 13390)
SETTLEMENT = (GAMMA[0], 13391)
END = 1796142480 * 10**9  # 16:28 UTC exclusive


def receipt():
    original = PRIOR.read_bytes()
    prior = json.loads(original)
    raw, hashes = read_evidence(ROOT, [META, WS, GAMMA, SETTLEMENT])
    meta, ws, gamma, settled = [raw[key] for key in (META, WS, GAMMA, SETTLEMENT)]
    cid = prior["cid"]
    check(
        all(r["condition_id"] == cid for r in raw.values())
        and [r["kind"] for r in (meta, ws, gamma, settled)]
        == ["market", "market_resolved", "market", "settlement"],
        "wrong contract or row type",
    )
    winner = gamma["winner_token"]
    person = gamma["outcomes"][gamma["tokens"].index(winner)]
    check(
        meta["slug"] == gamma["slug"] == prior["market"]
        and meta["tokens"] == gamma["tokens"]
        and meta["outcomes"] == gamma["outcomes"]
        and ws["winner_token"] == winner == settled["winner_token"]
        and person == prior["selected"]
        and prior["official_winner"] is None
        and gamma["closed"]
        and gamma["closed_ms"] == settled["closed_ms"]
        and gamma["source_received_ms"] == settled["source_received_ms"],
        "official outcome differs from original position",
    )
    accounts = {}
    with closing(
        sqlite3.connect(
            f"{(ROOT / 'paper.sqlite').resolve().as_uri()}?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        check(
            db.execute("select max(through) from segments").fetchone()[0] >= END,
            "cutoff not indexed",
        )
        rows = audit_rows(db, cid, END)
        check(
            not any(
                r["kind"] in {"censored", "outcome_conflict", "payout_revoked"}
                for r in rows
            ),
            "ambiguous market ledger",
        )
        for cell, (_, limit, _) in CELLS.items():
            (payment,) = [
                r for r in rows if r["kind"] == "settled" and r["cell"] == cell
            ]
            (order,) = [r for r in rows if r["kind"] == "placed" and r["cell"] == cell]
            old = prior["accounts"][cell]
            b = payment["body"]
            qty = Decimal(b["known_shares"])
            cost = qty * limit
            net = qty - cost
            check(
                payment["at"] == settled["recv_ns"]
                and payment["segment"] == SETTLEMENT[0]
                and b["closed_ms"] == gamma["closed_ms"]
                and b["winner"] == order["body"]["side"] == winner
                and not b["uncertain"]
                and qty == Decimal(old["shares"]) > 0
                and cost == Decimal(old["cost_usd"])
                and net == Decimal(b["known_pnl"]) == Decimal(old["pnl_if_win"]),
                "paper cash does not reconcile",
            )
            (previous,) = db.execute(
                "select count(*) from audit where kind='settled' and cell=? and at_ns<? "
                "and cast(json_extract(body,'$.known_shares') as real)>0",
                (cell, payment["at"]),
            ).fetchone()
            accounts[cell] = dict(
                shares=str(qty),
                cost_usd=str(cost),
                payout_usd=str(qty),
                net_usd=str(net),
                prior_settlements_with_known_shares=previous,
            )
    return dict(
        cutoff_exclusive=utc(END),
        cid=cid,
        market=gamma["slug"],
        outcomes=gamma["outcomes"],
        winner=person,
        winning_token=winner,
        gamma_close_utc=utc(gamma["closed_ms"] * 10**6),
        ws_venue_utc=utc(ws["venue_ms"] * 10**6),
        ws_received_utc=utc(ws["recv_ns"]),
        gamma_received_utc=utc(gamma["source_received_ms"] * 10**6),
        paper_settled_utc=utc(settled["recv_ns"]),
        prior_receipt=PRIOR.name,
        prior_sha256=sha256(original).hexdigest(),
        primary_rows=dict(contract=META, wire=WS, gamma=GAMMA, settlement=SETTLEMENT),
        segment_sha256=hashes,
        accounts=accounts,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2))
