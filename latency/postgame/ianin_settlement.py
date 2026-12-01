"""Compare the recorded Mirza–Ianin queue predictions with the subsequent public outcome."""

from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .engine import CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc


PRIOR = Path(__file__).with_name("first-queue-divergence-20261201T0758.json")
WS = ("01796120820061576000.jsonl.zst", 4398)
GAMMA = ("01796120910043702000.jsonl.zst", 43156)
SETTLEMENT = (GAMMA[0], 43157)
STOP = 1796121000000000000  # 10:30 UTC, exclusive.


def receipt():
    raw = PRIOR.read_bytes()
    prior = json.loads(raw)
    cid = prior["market_id"]
    events, hashes = read_evidence(ROOT, [WS, GAMMA, SETTLEMENT])
    wire, market, settlement = (events[k] for k in (WS, GAMMA, SETTLEMENT))
    winner = market["winner_token"]
    if not (
        market["kind"] == "market"
        and market["closed"]
        and wire["kind"] == "market_resolved"
        and settlement["kind"] == "settlement"
        and all(
            e["condition_id"] == cid and e["winner_token"] == winner
            for e in events.values()
        )
        and settlement["closed_ms"] == market["closed_ms"]
        and settlement["source_received_ms"] == market["source_received_ms"]
        and market["outcomes"][market["tokens"].index(winner)] == prior["selected"]
        and prior["official_outcome_at_cutoff"] is None
    ):
        raise ValueError("Unconfirmed winner or unexpected market")

    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        if db.execute("SELECT max(through) FROM segments").fetchone()[0] < STOP:
            raise ValueError("Accounting has not reached the cutoff")
        rows = audit_rows(db, cid, STOP)
    if any(r["kind"] in ("payout_revoked", "outcome_conflict") for r in rows):
        raise ValueError("Settlement was disputed before the cutoff")
    paid = [r for r in rows if r["kind"] == "settled"]
    if len(paid) != len(CELLS) or {r["cell"] for r in paid} != set(CELLS):
        raise ValueError("Expected exactly one receipt per scenario")

    result = {}
    for row in paid:
        cell, b = row["cell"], row["body"]
        budget, price, queue = CELLS[cell]
        prediction = prior["scenario_results"][f"{price}|{queue}"]
        qty = Decimal(b["known_shares"])
        cost = qty * price
        net = qty - cost
        if not (
            row["segment"] == SETTLEMENT[0]
            and row["at"] == settlement["recv_ns"]
            and b["winner"] == winner
            and b["closed_ms"] == market["closed_ms"]
            and b["uncertain"] is False
            and qty == Decimal(prediction["filled"])
            and cost == Decimal(prediction["cost_usd"])
            and net == Decimal(b["known_pnl"]) == Decimal(prediction["pnl_if_win_usd"])
        ):
            raise ValueError(
                f"Settled ledger differs from the frozen prediction for {cell}"
            )
        result[cell] = dict(
            budget=budget,
            limit=str(price),
            queue=queue,
            filled=str(qty),
            cost_usd=str(cost),
            payout_usd=str(qty),
            net_usd=str(net),
        )
    return dict(
        market_id=cid,
        winner=prior["selected"],
        cutoff_exclusive=utc(STOP),
        earlier_prediction_sha256=sha256(raw).hexdigest(),
        official_close_utc=utc(market["closed_ms"] * 10**6),
        ws_received_utc=utc(wire["recv_ns"]),
        gamma_http_received_utc=utc(market["source_received_ms"] * 10**6),
        paper_settlement_utc=utc(settlement["recv_ns"]),
        source_rows=dict(ws=WS, gamma=GAMMA, settlement=SETTLEMENT),
        segment_sha256=hashes,
        accounts=result,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, sort_keys=True, indent=2))
