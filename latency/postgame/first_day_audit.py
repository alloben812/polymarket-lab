"""Reconstruct first-day paper orders from the live SQLite audit, independently of raw replay."""

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import sqlite3

from .service import ROOT

FIRST = (
    1_796_094_841_531_592_000  # First direct book on 2026-12-01 at 03:14:01.531592 UTC.
)
END = FIRST + 86_400_000_000_000
COMPARE = (
    "orders",
    "filled_orders",
    "settled_filled",
    "losses",
    "settled_net_usd",
    "fills_awaiting_outcome",
    "open_orders",
    "uncertain",
    "settlement_incomplete",
)


@dataclass
class Order:
    side: str
    price: Decimal
    size: Decimal
    shares: Decimal = Decimal(0)
    prints: int = 0
    pnl: Decimal = Decimal(0)
    state: str = "open"
    uncertain: bool = False

    def apply(self, kind, body):
        if kind == "eligible_print":
            size = Decimal(body["fill"])
            if self.state != "open" or not 0 <= size <= self.size - self.shares:
                raise ValueError("Invalid print against a paper order")
            self.shares += size
            self.prints += size > 0
        elif kind in ("censored", "order_end"):
            key = "known_filled" if kind == "censored" else "filled"
            if self.state != "open" or self.shares != Decimal(body[key]):
                raise ValueError("Ending shares differ from the positive prints")
            self.state = kind
            self.uncertain = kind == "censored"
        elif kind == "settled":
            self.pnl = self.shares * (int(self.side == body["winner"]) - self.price)
            if (
                self.state == "settled"
                or self.shares != Decimal(body["known_shares"])
                or self.pnl != Decimal(body["known_pnl"])
                or self.uncertain != body["uncertain"]
            ):
                raise ValueError(
                    "Settlement differs from the order and executed shares"
                )
            self.state = kind
        else:
            raise ValueError(f"Unsupported first-day order event: {kind}")


def summarize(orders, capital_skips):
    fills = [order for order in orders if order.shares > 0]
    paid = [order for order in fills if order.state == "settled"]
    pending = [order for order in fills if order.state != "settled"]
    return dict(
        orders=len(orders),
        filled_orders=len(fills),
        positive_prints=sum(o.prints for o in fills),
        settled_filled=len(paid),
        settled_wins=sum(o.pnl > 0 for o in paid),
        losses=sum(o.pnl < 0 for o in paid),
        settled_net_usd=str(sum((o.pnl for o in paid), Decimal(0))),
        fills_awaiting_outcome=len(pending),
        settlement_incomplete=sum(
            o.state in ("order_end", "censored") for o in pending
        ),
        open_orders=sum(o.state == "open" for o in orders),
        uncertain=sum(o.uncertain for o in orders),
        uncertain_unsettled=sum(o.uncertain and o.state != "settled" for o in orders),
        filled_shares=str(sum((o.shares for o in fills), Decimal(0))),
        awaiting_shares=str(sum((o.shares for o in pending), Decimal(0))),
        capital_skips=capital_skips,
    )


def audit(database):
    orders, capital_skips = {}, Counter()
    with closing(
        sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        (first,) = db.execute(
            "SELECT min(state->>'$.first_book_ns') FROM capture_meter"
        ).fetchone()
        (through,) = db.execute("SELECT max(through) FROM segments").fetchone()
        if first != FIRST or (through or 0) < END:
            raise ValueError(
                "The processed capture does not cover the registered first day"
            )
        rows = db.execute(
            """SELECT cell,cid,kind,body FROM audit WHERE at_ns >= ? AND at_ns < ?
               AND cell IS NOT NULL ORDER BY seq""",
            (FIRST, END),
        )
        for cell, cid, kind, raw in rows:
            body = json.loads(raw)
            key = cell, cid
            if kind == "not_placed":
                capital_skips[cell] += body["reason"] == "capital"
            elif kind == "placed":
                if key in orders:
                    raise ValueError(f"Duplicate placement {key}")
                orders[key] = Order(
                    body["side"], Decimal(body["price"]), Decimal(body["shares"])
                )
            else:
                orders[key].apply(kind, body)
        if db.execute(
            "SELECT 1 FROM audit WHERE at_ns >= ? AND at_ns < ? AND kind='outcome_conflict' LIMIT 1",
            (FIRST, END),
        ).fetchone():
            raise ValueError("Conflicting outcomes need case-by-case reconciliation")

    cells = {
        cell: summarize(
            [o for (c, _), o in orders.items() if c == cell], capital_skips[cell]
        )
        for cell in sorted({c for c, _ in orders})
    }
    if len(cells) != 8:
        raise ValueError("Missing first-day model cell")
    return dict(
        start_ns=FIRST,
        end_exclusive_ns=END,
        cells=cells,
        distinct_markets=dict(
            placed=len({cid for _, cid in orders}),
            bought=len({cid for (_, cid), o in orders.items() if o.shares > 0}),
            execution_size_unknown=len(
                {cid for (_, cid), o in orders.items() if o.uncertain}
            ),
        ),
        replay_comparison_fields=[*COMPARE, "skips.capital"],
        audit_scope="Order events and official settlements as received. Raw books, queue progression, gap duration, capital balances and final P/L are outside this audit.",
    )


def compare(result, report):
    if (
        report["first_book_utc"] != "2026-12-01T03:14:01.531+00:00"
        or report["target_utc"] != "2026-12-02T03:14:01.531+00:00"
        or not report["elapsed_window_complete"]
        or report["calendar_days"] != 1
        or result["cells"].keys() != report["cells"].keys()
    ):
        raise ValueError("Supply a completed first-day report with all eight models")
    for cell, row in result["cells"].items():
        other = report["cells"][cell]
        for key in COMPARE:
            if Decimal(str(row[key])) != Decimal(str(other[key])):
                raise ValueError(f"{cell} {key}: {row[key]} versus {other[key]}")
        if row["capital_skips"] != other["skips"].get("capital", 0):
            raise ValueError(f"{cell}: different number of capital skips")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--compare",
        metavar="REPORT_JSON",
        type=Path,
        help="Also compare order and settlement totals to the raw --days 1 replay.",
    )
    args = cli.parse_args()
    result = audit(ROOT / "paper.sqlite")
    if args.compare:
        compare(result, json.loads(args.compare.read_bytes()))
    print(json.dumps(result, sort_keys=True, indent=2))
