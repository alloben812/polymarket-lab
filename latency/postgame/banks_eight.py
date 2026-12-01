"""First recorded postgame market with a positive paper buy in all eight scenarios."""

from contextlib import closing
from decimal import Decimal
import json
import sqlite3

from .engine import CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc
from .first_queue_divergence import check

STOP = 1796135760 * 10**9  # 14:36 UTC exclusive
TARGET = "1000|0.990|conservative"
META = ("01796094840399520000.jsonl.zst", 335)


def receipt():
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        check(
            db.execute("select max(through) from segments").fetchone()[0] >= STOP,
            "unindexed cutoff",
        )
        hits = db.execute(
            """select cid,cell,min(at_ns) from audit where kind='eligible_print' and
            at_ns<? and cast(json_extract(body,'$.fill') as real)>0 group by cid,cell""",
            (STOP,),
        ).fetchall()
        first_by_market = {}
        for cid, cell, at in hits:
            check(cell in CELLS, "unknown scenario")
            first_by_market.setdefault(cid, {})[cell] = at
        shared = sorted(
            (max(times.values()), cid)
            for cid, times in first_by_market.items()
            if times.keys() == CELLS.keys()
        )
        first_small = min(
            (times[TARGET], cid)
            for cid, times in first_by_market.items()
            if TARGET in times
        )
        check(
            shared == [first_small],
            "first eight-way purchase differs from first conservative small-account .990 purchase",
        )
        first, cid = first_small
        rows = audit_rows(db, cid, STOP)
    (signal,) = [r for r in rows if r["kind"] == "signal"]
    placed = {r["cell"]: r for r in rows if r["kind"] == "placed"}
    fills = [r for r in rows if r["kind"] == "eligible_print"]
    check(
        set(placed) == CELLS.keys()
        and len(fills) == len(CELLS)
        and {r["cell"] for r in fills} == CELLS.keys(),
        "absent or repeated scenario",
    )
    check(
        not any(
            r["kind"]
            in (
                "settled",
                "market_closed",
                "outcome_conflict",
                "censored",
                "payout_revoked",
            )
            for r in rows
        ),
        "market resolved or censored",
    )
    refs = sorted({(r["segment"], r["body"]["row"]) for r in fills})
    (book_ref,) = {tuple(r["body"]["source"]) for r in placed.values()}
    evidence, hashes = read_evidence(ROOT, [META, book_ref, *refs])
    market = evidence[META]
    side = signal["body"]["side"]
    check(
        market["kind"] == "market"
        and not market["closed"]
        and all(r["condition_id"] == cid for r in evidence.values()),
        "wrong contract",
    )
    check(
        evidence[book_ref]["asset_id"] == side
        and evidence[book_ref]["recv_ns"] < signal["at"] + 10**9,
        "invalid placement input",
    )
    check(
        len(refs) == len({evidence[ref]["transaction_hash"] for ref in refs}) == 2,
        "expected two separate public trades",
    )
    prices = {}
    tape = []
    for ref in refs:
        trade = evidence[ref]
        token = trade["asset_id"]
        px = Decimal(trade["price"])
        check(
            trade["kind"] == "last_trade_price"
            and token in market["tokens"]
            and (trade["side"], token == side) in [("BUY", False), ("SELL", True)],
            "not a sale on the selected side",
        )
        prices[ref] = px if token == side else 1 - px
        tape.append(
            dict(
                utc=utc(trade["recv_ns"]),
                row=ref,
                side=trade["side"],
                price=trade["price"],
                shares=trade["size"],
                outcome=market["outcomes"][market["tokens"].index(token)],
                equivalent_sell_price=str(prices[ref]),
                tx=trade["transaction_hash"],
            )
        )
    accounts = {}
    for r in fills:
        cell = r["cell"]
        limit = CELLS[cell][1]
        order = placed[cell]
        b = r["body"]
        ref = (r["segment"], b["row"])
        src = evidence[ref]
        qty = Decimal(b["fill"])
        cost = qty * limit
        check(
            order["at"] == signal["at"] + 10**9
            and order["body"]["side"] == side
            and Decimal(order["body"]["price"]) == limit
            and Decimal(order["body"]["ahead"]) == Decimal(b["ahead_before"]) == 0
            and Decimal(order["body"]["shares"]) == qty > 0,
            "placement or starting queue does not reconcile",
        )
        check(
            src["side"] == b["side"]
            and src["asset_id"] == b["token"]
            and src["recv_ns"] == r["at"]
            and src["venue_ms"] == b["venue_ms"]
            and Decimal(b["volume"]) == Decimal(src["size"]) >= qty
            and b["level"] == prices[ref] * 10000
            and prices[ref] <= limit,
            "fill differs from public print",
        )
        accounts[cell] = dict(
            fill_utc=utc(r["at"]),
            shares=str(qty),
            cost_usd=str(cost),
            pnl_if_win=str(qty - cost),
            pnl_if_loss=str(-cost),
        )
    return dict(
        cutoff=utc(STOP),
        cid=cid,
        market=market["slug"],
        selected=market["outcomes"][market["tokens"].index(side)],
        signal=utc(signal["at"]),
        placement=utc(signal["at"] + 10**9),
        first_positive_all_eight=utc(first),
        number_of_all_eight_markets=len(shared),
        previous_target_positive_markets=sum(
            t < first for _, cell, t in hits if cell == TARGET
        ),
        official_winner=None,
        public_prints=tape,
        market_row=META,
        placement_source=book_ref,
        segment_sha256=hashes,
        accounts=accounts,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
