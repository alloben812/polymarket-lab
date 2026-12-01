"""Verify the official Vasilev outcome against the published 13:07 queue prediction."""

from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .engine import CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc
from .vasilev_queue import META, check

PRIOR = Path(__file__).with_name("vasilev-queue-20261201T1307.json")
WS = ("01796130780039499000.jsonl.zst", 8590)
GAMMA = ("01796130900070043000.jsonl.zst", 21628)
PAID = (GAMMA[0], 21629)
END = 1796131260 * 10**9  # 13:21 UTC exclusive


def receipt():
    original = PRIOR.read_bytes()
    prediction = json.loads(original)
    cid = prediction["cid"]
    raw, hashes = read_evidence(ROOT, [META, WS, GAMMA, PAID])
    start, ws, gamma, paid = (raw[k] for k in (META, WS, GAMMA, PAID))
    check(
        tuple(r["kind"] for r in (start, ws, gamma, paid))
        == ("market", "market_resolved", "market", "settlement"),
        "unexpected primary row kinds",
    )
    check(
        all(r["condition_id"] == cid for r in raw.values())
        and start["slug"] == gamma["slug"] == prediction["market"]
        and start["tokens"] == gamma["tokens"]
        and start["outcomes"] == gamma["outcomes"] == prediction["players"],
        "changed contract",
    )
    winner = gamma["winner_token"]
    person = gamma["outcomes"][gamma["tokens"].index(winner)]
    check(
        ws["winner_token"] == paid["winner_token"] == winner
        and gamma["closed"]
        and gamma["closed_ms"] == paid["closed_ms"]
        and gamma["source_received_ms"] == paid["source_received_ms"]
        and prediction["official_winner"] is None
        and person == prediction["side"],
        "unconfirmed outcome",
    )
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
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
            r["kind"] in ("censored", "outcome_conflict", "payout_revoked")
            for r in rows
        ),
        "accounting conflict",
    )
    accounts = {}
    closed_at = set()
    for cell, (_, price, _) in CELLS.items():
        prior = prediction["accounts"][cell]
        own = [r for r in rows if r["cell"] == cell]
        quantity = Decimal(prior["filled"])
        cost = price * quantity
        settled = [r for r in own if r["kind"] == "settled"]
        ended = [r for r in own if r["kind"] == "order_end"]
        if prior["action"] == "not_placed_capital":
            check(
                [(r["kind"], r["body"].get("reason")) for r in own]
                == [("not_placed", "capital")],
                "unexpected small-budget activity",
            )
            accounts[cell] = dict(placed=False, cost="0", payout="0", net="0")
            continue
        (end,) = ended
        (row,) = settled
        b = row["body"]
        released = Decimal(end["body"]["released"])
        closed_at.add(end["at"])
        check(
            end["body"]["reason"] == "bid_exit"
            and Decimal(end["body"]["filled"]) == quantity
            and cost + released == 50,
            "collateral does not reconcile",
        )
        check(
            row["segment"] == PAID[0]
            and row["at"] == paid["recv_ns"]
            and b["closed_ms"] == gamma["closed_ms"]
            and b["winner"] == winner
            and not b["uncertain"]
            and Decimal(b["known_shares"]) == quantity
            and Decimal(b["known_pnl"])
            == quantity - cost
            == Decimal(prior["pnl_if_win_on_known_qty"]),
            "settled shares or cash differ from frozen prediction",
        )
        accounts[cell] = dict(
            placed=True,
            released_at_order_end=str(released),
            retained_cost=str(cost),
            payout=str(quantity),
            net=str(quantity - cost),
        )
    (order_end_ns,) = closed_at
    sources = dict(original_contract=META, ws=WS, gamma=GAMMA, settlement=PAID)
    return dict(
        cutoff_exclusive=utc(END),
        market=gamma["slug"],
        cid=cid,
        winning_token=winner,
        winner=person,
        official_close=utc(gamma["closed_ms"] * 10**6),
        paper_order_end=utc(order_end_ns),
        ws_received=utc(ws["recv_ns"]),
        gamma_http_received=utc(gamma["source_received_ms"] * 10**6),
        paper_settled=utc(paid["recv_ns"]),
        rows=sources,
        primary_row_sha256={
            name: sha256(
                json.dumps(raw[ref], sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            for name, ref in sources.items()
        },
        source_segment_sha256=hashes,
        frozen_prediction_sha256=sha256(original).hexdigest(),
        accounts=accounts,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2))
