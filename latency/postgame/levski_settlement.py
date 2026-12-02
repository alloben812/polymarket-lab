"""Verify the Levski NO paper settlement against the sealed book, print, gap and outcome."""

from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .engine import BUDGET, CELLS, NS
from .first_day_audit import END as FIRST_DAY_END
from .first_fill import ROOT, audit_rows, read_evidence, utc
from .first_uncertain_settlements import check


CID = "0x3f8054255eedc9c4a30cda608f52b02a9c42eea124397d204383892d3986c6a5"
STOP = 1796197200000000000  # 2026-12-02 07:40 UTC, exclusive.
REFS = {
    "book": ("01796114880019746000.jsonl.zst", 4878),
    "trade": ("01796125830040441000.jsonl.zst", 40351),
    "gap": ("01796125860009898000.jsonl.zst", 16861),
    "first_book_after_gap": ("01796125896599527000.jsonl.zst", 4),
    "ws": ("01796197080020014000.jsonl.zst", 11314),
    "gamma": ("01796197170133896000.jsonl.zst", 15957),
    "settlement": ("01796197170133896000.jsonl.zst", 15958),
}


def receipt():
    raw, digests = read_evidence(ROOT, REFS.values())
    book, trade, gap, resume, ws, market, paid = (raw[r] for r in REFS.values())
    check(
        [r["kind"] for r in (book, trade, gap, resume, ws, market, paid)]
        == [
            "price_change",
            "last_trade_price",
            "gap",
            "book",
            "market_resolved",
            "market",
            "settlement",
        ],
        "source row types changed",
    )
    check(
        all(r["condition_id"] == CID for r in (book, trade, ws, market, paid)),
        "foreign market",
    )
    yes, no = market["tokens"]
    check(
        market["outcomes"] == ["Yes", "No"]
        and market["closed"]
        and market["slug"] == "bul-ses-lev-2026-11-29-lev"
        and all(r["winner_token"] == no for r in (ws, market, paid))
        and paid["source_received_ms"] == market["source_received_ms"]
        and paid["closed_ms"] == market["closed_ms"],
        "official outcome mismatch",
    )
    check(
        book["asset_id"] == no
        and trade["asset_id"] == yes
        and trade["side"] == "BUY"
        and gap["reason"] == "no_receipts"
        and gap.get("condition_id") is None
        and trade["recv_ns"]
        < gap["since_ns"]
        < resume["recv_ns"]
        < ws["recv_ns"]
        < paid["recv_ns"]
        < STOP,
        "book, print or connection chronology mismatch",
    )

    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        check(
            db.execute("SELECT max(through) FROM segments").fetchone()[0] >= STOP,
            "incomplete ledger",
        )
        rows = audit_rows(db, CID, STOP)
    (signal,) = [r for r in rows if r["kind"] == "signal"]
    check(
        signal["body"]["side"] == no
        and len([r for r in rows if r["kind"] == "settled"]) == 8
        and not any(r["kind"] in ("payout_revoked", "outcome_conflict") for r in rows),
        "ledger outcome",
    )
    projected_no = 1 - D(trade["price"])
    first_day = Path(__file__).with_name("first-day-20261202.json").read_bytes()
    earlier = json.loads(first_day)["cells"]
    check(
        trade["recv_ns"] < FIRST_DAY_END < paid["recv_ns"],
        "first-day boundary mismatch",
    )
    result = {}
    for cell, (_, limit, _) in CELLS.items():
        events = [r for r in rows if r["cell"] == cell]
        kinds = [r["kind"] for r in events]
        full = limit == D(".995")
        check(
            earlier[cell]["fills_awaiting_outcome"] == int(full),
            "first-day pending fills mismatch",
        )
        expected = (
            ["placed", "eligible_print", "order_end", "settled"]
            if full
            else ["placed", "censored", "settled"]
        )
        check(kinds == expected, f"unexpected order history for {cell}")
        placement, at_gap, settlement = events[0], events[-2], events[-1]
        order, end, payout = (r["body"] for r in (placement, at_gap, settlement))
        size, known = D(order["shares"]), D(payout["known_shares"])
        check(
            placement["at"] == signal["at"] + NS
            and order["side"] == no
            and D(order["price"]) == limit
            and tuple(order["source"]) == REFS["book"]
            and order["last_book_ns"] == book["recv_ns"]
            and D(book["best_bid"]) < limit < D(book["best_ask"])
            and at_gap["at"] == gap["since_ns"]
            and at_gap["segment"] == REFS["gap"][0]
            and settlement["at"] == paid["recv_ns"]
            and settlement["segment"] == REFS["settlement"][0]
            and payout["winner"] == no
            and payout["closed_ms"] == paid["closed_ms"]
            and payout["uncertain"] == (not full),
            f"order or settlement mismatch for {cell}",
        )
        if full:
            fill = events[1]
            check(
                (fill["segment"], fill["body"]["row"]) == REFS["trade"]
                and fill["at"] == trade["recv_ns"]
                and fill["body"]["token"] == yes
                and D(fill["body"]["level"]) / 10000 == projected_no < limit
                and D(fill["body"]["volume"]) == D(trade["size"]) >= size
                and D(fill["body"]["fill"]) == known == size == D(end["filled"])
                and end["reason"] == "fully_filled_before_gap",
                f"unverified execution for {cell}",
            )
            held = BUDGET - D(end["released"])
            check(held == limit * known, "reserve does not match confirmed inventory")
        else:
            check(
                projected_no > limit
                and D(end["known_filled"]) == known == 0
                and end["reason"] == gap["reason"],
                f"invalid uncertain fill for {cell}",
            )
            held = BUDGET
        pnl = known * (1 - limit)
        check(D(payout["known_pnl"]) == pnl, f"known P/L mismatch for {cell}")
        result[cell] = dict(
            known_shares=known,
            maximum_shares=size,
            execution_uncertain=not full,
            known_cost_usd=known * limit,
            known_winner_payout_usd=known,
            known_pnl_usd=pnl,
            maximum_model_pnl_usd=size * (1 - limit),
            released_at_gap_usd=BUDGET - held,
            held_at_settlement_usd=held,
            cash_return_at_settlement_floor_usd=held + pnl,
        )

    return dict(
        cutoff_exclusive=utc(STOP),
        first_day_cutoff_exclusive=utc(FIRST_DAY_END),
        first_day_report_sha256=sha256(first_day).hexdigest(),
        market=market["slug"],
        winner="No",
        signal_utc=utc(signal["at"]),
        placed_utc=utc(signal["at"] + NS),
        print_utc=utc(trade["recv_ns"]),
        print_mirrored_no_price=projected_no,
        gap_since_utc=utc(gap["since_ns"]),
        next_connection_book_utc=utc(resume["recv_ns"]),
        official_close_utc=utc(paid["closed_ms"] * 10**6),
        ws_winner_utc=utc(ws["recv_ns"]),
        gamma_received_utc=utc(paid["source_received_ms"] * 10**6),
        paper_return_utc=utc(paid["recv_ns"]),
        accounts=result,
        segment_rows_zero_based=REFS,
        segment_sha256=digests,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2, default=str))
