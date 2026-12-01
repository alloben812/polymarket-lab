"""Reproduce the first paid postgame fill skipped by the paired smaller account."""

from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from .engine import CELLS
from .first_capital_limit import require
from .first_fill import ROOT, audit_rows, read_evidence, utc


STOP = 1796127300000000000  # 12:15 UTC exclusive
AT_PLACEMENT = ("01796117940015118000.jsonl.zst", 28842)
TRADE = ("01796119080011221000.jsonl.zst", 28699)
WS = ("01796126580022614000.jsonl.zst", 29573)
MARKET = ("01796127000107772000.jsonl.zst", 35475)
SETTLEMENT = (MARKET[0], 35476)


def receipt():
    raw, hashes = read_evidence(ROOT, [AT_PLACEMENT, TRADE, WS, MARKET, SETTLEMENT])
    trade, ws, market, settlement = [raw[k] for k in (TRADE, WS, MARKET, SETTLEMENT)]
    cid = market["condition_id"]
    winner = market["winner_token"]
    require(all(r["condition_id"] == cid for r in raw.values()), "market mismatch")
    require(
        market["kind"] == "market"
        and market["closed"]
        and ws["kind"] == "market_resolved"
        and settlement["kind"] == "settlement"
        and ws["winner_token"] == settlement["winner_token"] == winner
        and market["closed_ms"] == settlement["closed_ms"],
        "unconfirmed official winner",
    )
    require(
        trade["kind"] == "last_trade_price"
        and trade["side"] == "BUY"
        and trade["asset_id"] in market["tokens"]
        and trade["asset_id"] != winner,
        "unexpected public trade",
    )
    level = 1 - Decimal(trade["price"])

    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        require(
            db.execute("select max(through) from segments").fetchone()[0] >= STOP,
            "unindexed cutoff",
        )
        # A positive observed quantity and a matching smaller-account refusal at
        # the same limit and queue distinguish a budget effect from a queue effect.
        matches = db.execute(
            """
          select s.cid, min(s.at_ns)
          from audit s join audit refusal on s.cid=refusal.cid
            and refusal.cell=replace(s.cell,'5000|','1000|')
          where s.cell like '5000|%' and s.kind='settled' and s.at_ns<?
            and cast(json_extract(s.body,'$.known_shares') as real)>0
            and refusal.kind='not_placed' and json_extract(refusal.body,'$.reason')='capital'
            and refusal.at_ns<s.at_ns
          group by s.cid order by min(s.at_ns),s.cid""",
            (STOP,),
        ).fetchall()
        require(
            matches == [(cid, settlement["recv_ns"])], "first paid budget split differs"
        )
        rows = audit_rows(db, cid, STOP)
    require(
        not any(r["kind"] in ("payout_revoked", "outcome_conflict") for r in rows),
        "disputed settlement",
    )
    (signal,) = [r for r in rows if r["kind"] == "signal"]
    require(signal["body"]["side"] == winner, "selected side differs from winner")
    book_event = raw[AT_PLACEMENT]
    require(
        book_event["asset_id"] == winner
        and book_event["kind"] == "price_change"
        and book_event["recv_ns"] <= signal["at"] + 10**9,
        "placement source unavailable at attempt",
    )
    accounts = {}
    for cell, (budget, price, queue) in CELLS.items():
        events = {
            kind: [r for r in rows if r["cell"] == cell and r["kind"] == kind]
            for kind in ("placed", "not_placed", "eligible_print", "settled")
        }
        (attempt,) = events["placed"] + events["not_placed"]
        require(attempt["at"] == signal["at"] + 10**9, "misordered attempt")
        if budget == 1000:
            require(
                attempt["kind"] == "not_placed"
                and attempt["body"]["reason"] == "capital"
                and not events["settled"]
                and not events["eligible_print"],
                "unexpected small-account execution",
            )
            accounts[cell] = dict(
                action="not_placed_capital", paid_shares="0", net_usd="0"
            )
            continue
        (fill,) = events["eligible_print"]
        (paid,) = events["settled"]
        b = fill["body"]
        qty = Decimal(b["fill"])
        cost = qty * price
        require(
            attempt["kind"] == "placed"
            and tuple(attempt["body"]["source"]) == AT_PLACEMENT
            and attempt["body"]["side"] == winner
            and Decimal(attempt["body"]["price"]) == price
            and Decimal(attempt["body"]["shares"]) == qty,
            "placed order differs from fill",
        )
        require(
            (fill["segment"], b["row"]) == TRADE
            and fill["at"] == trade["recv_ns"]
            and b["venue_ms"] == trade["venue_ms"]
            and b["token"] == trade["asset_id"]
            and b["side"] == trade["side"]
            and Decimal(b["volume"]) == Decimal(trade["size"]) >= qty
            and b["level"] == 10000 * level
            and level < price,
            "wire trade differs from ledger",
        )
        body = paid["body"]
        require(
            paid["segment"] == SETTLEMENT[0]
            and paid["at"] == settlement["recv_ns"]
            and body["winner"] == winner
            and body["closed_ms"] == market["closed_ms"]
            and not body["uncertain"]
            and qty == Decimal(body["known_shares"])
            and qty - cost == Decimal(body["known_pnl"]),
            "settlement does not reconcile",
        )
        accounts[cell] = dict(
            action="placed",
            paid_shares=str(qty),
            cost_usd=str(cost),
            payout_usd=str(qty),
            net_usd=str(qty - cost),
        )
    return dict(
        cutoff_exclusive=utc(STOP),
        market_id=cid,
        market=market["slug"],
        players=market["outcomes"],
        winner=market["outcomes"][market["tokens"].index(winner)],
        signal_utc=utc(signal["at"]),
        attempt_utc=utc(signal["at"] + 10**9),
        placement_source_row=AT_PLACEMENT,
        market_audit_sha256=sha256(
            json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        trade=dict(
            row=TRADE,
            received=utc(trade["recv_ns"]),
            side=trade["side"],
            participant=market["outcomes"][market["tokens"].index(trade["asset_id"])],
            price=trade["price"],
            size=trade["size"],
            equivalent_selected_sell_price=str(level),
            tx=trade["transaction_hash"],
        ),
        official_close=utc(market["closed_ms"] * 10**6),
        ws=utc(ws["recv_ns"]),
        gamma_received=utc(market["source_received_ms"] * 10**6),
        paper_settlement=utc(settlement["recv_ns"]),
        official_rows=dict(ws=WS, gamma=MARKET, settlement=SETTLEMENT),
        sha256=hashes,
        paid_markets_with_paired_capital_skip=len(matches),
        accounts=accounts,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
