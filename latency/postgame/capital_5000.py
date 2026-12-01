"""Reconcile the first USD 5,000 capital refusals from the receipt-ordered paper ledger."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from .engine import BUDGET, CELLS
from .first_capital_limit import cash_text, require
from .first_fill import ROOT, read_evidence, utc

STOP = 1796160960000000000  # 21:36 UTC exclusive
META = "01796094840399520000.jsonl.zst"
MARKETS = [(META, i) for i in (622, 623, 648)]
BOOKS = [
    ("01796158710002525000.jsonl.zst", 23633),
    ("01796158740022297000.jsonl.zst", 16717),
    ("01796160570002196000.jsonl.zst", 91433),
]
TRADE = ("01796160750003386000.jsonl.zst", 117515)
WIN = ("01796160060068521000.jsonl.zst", 62939)


def replay(rows, watch, refs):
    holds, free, gains = (
        {c: {} for c in CELLS},
        {c: D(v[0]) for c, v in CELLS.items()},
        Counter(),
    )
    outcomes, signals, attempts = {}, {}, defaultdict(dict)
    fills = Counter()
    closed = set()
    digest = sha256()
    for seq, ns, cid, cell, kind, segment, raw in rows:
        digest.update(
            json.dumps(
                [seq, ns, cid, cell, kind, segment, raw], separators=(",", ":")
            ).encode()
            + b"\n"
        )
        b = json.loads(raw)
        if kind == "signal":
            signals[cid] = b
        if kind == "market_closed":
            closed.add(cid)
            if b["winner"]:
                outcomes[cid] = b["winner"]
        if kind in ("placed", "not_placed") and cid in watch:
            require(cell not in attempts[cid], "multiple attempts")
            attempts[cid][cell] = dict(
                free_before=cash_text(free[cell]),
                held_before=cash_text(sum(holds[cell].values())),
                action=b.get("reason", kind),
            )
        if kind == "placed":
            require(
                free[cell] >= BUDGET and cid not in holds[cell],
                "placement exceeds available cash",
            )
            if cid in watch:
                require(b["source"] == list(refs[cid]), "placement book")
            holds[cell][cid] = BUDGET
            free[cell] -= BUDGET
        elif kind == "not_placed" and b["reason"] == "capital":
            require(free[cell] < BUDGET, "capital refusal with sufficient free cash")
        elif kind == "order_end":
            release = D(b["released"])
            require(0 <= release <= holds[cell][cid], "unaccounted release")
            holds[cell][cid] -= release
            free[cell] += release
        elif kind == "settled":
            require(
                signals[cid]["side"] == b["winner"] == outcomes[cid],
                "a losing settlement requires its safe-release bound",
            )
            net = D(b["known_pnl"])
            require(net == D(b["known_shares"]) * (1 - CELLS[cell][1]), "winner payout")
            free[cell] += holds[cell].pop(cid) + net
            gains[cell] += net
        elif kind == "eligible_print" and cid in watch:
            quantity = D(b["fill"])
            if quantity:
                require(
                    (segment, b["row"]) == TRADE
                    and ns == 1796160778974014000
                    and b["side"] == "SELL"
                    and D(b["volume"]) == D("31.25")
                    and b["level"] == 9830,
                    "different confirmed print",
                )
                fills[cid, cell] += quantity
        elif kind not in (
            "not_placed",
            "censored",
            "eligible_print",
            "gap",
            "signal",
            "tick_conflict",
            "market_closed",
        ):
            raise ValueError(f"unexpected ledger action {kind}")
    for cell, (budget, _, _) in CELLS.items():
        require(
            free[cell] + sum(holds[cell].values()) == budget + gains[cell],
            "unbalanced account",
        )
    return digest.hexdigest(), attempts, fills, closed, outcomes, signals


def receipt():
    source, hashes = read_evidence(ROOT, [*MARKETS, *BOOKS, TRADE, WIN])
    markets = [source[p] for p in MARKETS]
    ids = [m["condition_id"] for m in markets]
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        require(
            db.execute("select max(through) from segments").fetchone()[0] >= STOP,
            "incomplete cutoff",
        )
        rows = db.execute(
            "select seq,at_ns,cid,cell,kind,segment,body from audit where at_ns<? order by seq",
            (STOP,),
        ).fetchall()
    skips = defaultdict(set)
    for _, ns, cid, cell, k, _, raw in rows:
        if k == "not_placed" and json.loads(raw)["reason"] == "capital":
            skips[ns, cid].add(cell)
    first_large = min(
        key for key, cells in skips.items() if any(CELLS[c][0] == 5000 for c in cells)
    )
    first_eight = min(key for key, cells in skips.items() if cells == CELLS.keys())
    require([first_large[1], first_eight[1]] == ids[:2], "different first refusals")
    digest, attempts, fills, closed, wins, signals = replay(
        rows, ids, dict(zip(ids, BOOKS, strict=True))
    )
    require(
        source[WIN]["closed"]
        and source[WIN]["winner_token"] == wins[ids[0]]
        and source[WIN]["condition_id"] == ids[0],
        "Gamma outcome",
    )
    trade = source[TRADE]
    require(
        trade["kind"] == "last_trade_price"
        and trade["condition_id"] == ids[2]
        and trade["asset_id"] == signals[ids[2]]["side"]
        and trade["side"] == "SELL"
        and D(trade["price"]) == D(".983")
        and D(trade["size"]) == D("31.25"),
        "sealed Luton trade",
    )
    detail = {}
    for m, book_ref in zip(markets, BOOKS, strict=True):
        cid = m["condition_id"]
        selected = signals[cid]["side"]
        book = source[book_ref]
        require(
            set(attempts[cid]) == CELLS.keys()
            and book["condition_id"] == cid
            and book["recv_ns"] == signals[cid]["last_book_ns"],
            "missing scenario or prior book",
        )
        detail[m["slug"]] = dict(
            cid=cid,
            side=m["outcomes"][m["tokens"].index(selected)],
            closed=cid in closed,
            official_winner=m["outcomes"][m["tokens"].index(wins[cid])]
            if cid in wins
            else None,
            attempts=attempts[cid],
            known_shares={c: str(fills[cid, c]) for c in CELLS},
        )
    return dict(
        cutoff_exclusive=utc(STOP),
        first_large_refusal=utc(first_large[0]),
        first_all_eight_refusal=utc(first_eight[0]),
        budget_per_order=str(BUDGET),
        ledger_rows=len(rows),
        ledger_sha256=digest,
        sealed_sha256=hashes,
        markets=detail,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), ensure_ascii=False, indent=2, sort_keys=True))
