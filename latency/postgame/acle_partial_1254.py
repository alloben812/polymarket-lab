"""Check the ten-share NO fill before the December 2 gap, as of 12:54 UTC."""

from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json
import sqlite3

from .capital_5000 import replay
from .capture import read_segment
from .engine import BUDGET, CELLS, NS
from .first_fill import ROOT, audit_rows, read_evidence, utc
from .first_uncertain_settlements import check

CID = "0xc6bf6d0566eab8fd179a57cd0c98f82d6da79cd4448ab4df9163226fe26c3ba2"
END = 1796216040000000000
META = ("01796119620022434000.jsonl.zst", 14453)
SEED = ("01796212080040921000.jsonl.zst", 19013)
BOOK = ("01796212110067648000.jsonl.zst", 74048)
TRADE = ("01796212230000405000.jsonl.zst", 30495)
MANIFEST = "77ee641f5695f62a5048f23a0ab369771bddd7b0c89e6b5a1636f905ba3e6f0f"


def receipt():
    src, hashes = read_evidence(ROOT, [META, SEED, BOOK, TRADE])
    meta, seed, book, trade = (src[k] for k in (META, SEED, BOOK, TRADE))
    check(all(r["condition_id"] == CID for r in src.values()), "wrong condition")
    yes, no = meta["tokens"]
    check(
        meta["outcomes"] == ["Yes", "No"] and not meta["winner_token"], "market sides"
    )
    check(
        seed["asset_id"] == book["asset_id"] == no
        and seed["side"] == "BUY"
        and D(seed["price"]) == D(".990")
        and book["best_bid"] == "0.99",
        "NO bid",
    )
    check(trade["asset_id"] == yes and trade["side"] == "BUY", "direct YES buy")
    price, size = 1 - D(trade["price"]), D(trade["size"])
    check((price, size) == (D(".990"), D(10)), "raw trade")

    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        check(
            db.execute("SELECT max(through) FROM segments").fetchone()[0] >= END,
            "unsealed cutoff",
        )
        rows = audit_rows(db, CID, END)
        (signal,) = [r for r in rows if r["kind"] == "signal"]
        at = signal["at"] + NS
        history = db.execute(
            "SELECT seq,at_ns,cid,cell,kind,segment,body FROM audit WHERE at_ns<=? ORDER BY seq",
            (at,),
        )
        ledger_hash, attempts, *_ = replay(history, {CID}, {CID: BOOK})
    accounts = attempts[CID]
    check(
        set(accounts) == set(CELLS) and signal["body"]["side"] == no,
        "missing account or side",
    )
    orders = {r["cell"]: r["body"] for r in rows if r["kind"] == "placed"}
    checks = {r["cell"]: r for r in rows if r["kind"] == "eligible_print"}
    censored = {r["cell"]: r for r in rows if r["kind"] == "censored"}
    check(
        len(orders) == 2 and orders.keys() == checks.keys() == censored.keys(),
        "unexpected orders",
    )
    check(
        sum(r["kind"] == "eligible_print" for r in rows) == 2,
        "additional eligible prints",
    )
    check(
        {r["kind"] for r in rows}
        == {
            "signal",
            "placed",
            "not_placed",
            "eligible_print",
            "censored",
            "gap",
            "tick_conflict",
        },
        "market outcome or audit changed",
    )

    files = sorted(
        p for p in (ROOT / "segments").glob("*.zst") if SEED[0] <= p.name <= TRADE[0]
    )
    manifest = sha256()
    prints, changes = [], []
    depth = D(seed["size"])
    for path in files:
        manifest.update(
            f"{path.name} {sha256(path.read_bytes()).hexdigest()}\n".encode()
        )
        for i, e in enumerate(read_segment(path)):
            ref = path.name, i
            if not SEED <= ref <= TRADE:
                continue
            check(
                e["kind"] != "gap" or e.get("condition_id") not in (None, CID),
                "gap before print",
            )
            if e.get("condition_id") != CID:
                continue
            if e["kind"] == "last_trade_price":
                prints.append(ref)
            if e.get("asset_id") != no:
                continue
            if (
                e["kind"] == "price_change"
                and e["side"] == "BUY"
                and D(e["price"]) == price
            ):
                new = D(e["size"])
            elif e["kind"] == "book":
                new = next((D(q) for p, q in e["bids"] if D(p) == price), D(0))
            else:
                continue
            if new != depth:
                check(e["recv_ns"] > at, "depth changed before placement")
                changes.append((e["recv_ns"], depth, new))
            depth = new
    check(manifest.hexdigest() == MANIFEST and prints == [TRADE], "wire window changed")
    (rise, drop) = changes[:2]
    initial = D(seed["size"])
    check(
        rise[1:] == (initial, D("1610.4")) and drop[1:] == (rise[2], initial),
        "unmatched reduction",
    )
    check(
        drop[1] - drop[2] >= initial and drop[0] + NS < trade["recv_ns"],
        "immature reduction",
    )
    for cell, order in orders.items():
        event = checks[cell]
        b = event["body"]
        check(
            order["tick"] == 100 and D(order["price"]) == price and order["side"] == no,
            "invalid limit or side",
        )
        ahead = initial if CELLS[cell][2] == "conservative" else D(0)
        filled = min(D(order["shares"]), max(D(0), size - ahead))
        check(
            D(order["ahead"]) == initial and order["last_book_ns"] == book["recv_ns"],
            "entry book",
        )
        check(
            event["at"] == trade["recv_ns"] and (event["segment"], b["row"]) == TRADE,
            "print source",
        )
        check(
            (b["token"], b["side"], D(b["volume"]), b["venue_ms"], b["level"])
            == (yes, trade["side"], size, trade["venue_ms"], int(price * 10000)),
            "execution level",
        )
        check(
            D(b["ahead_before"]) == ahead
            and D(b["fill"]) == filled == D(censored[cell]["body"]["known_filled"]),
            "fill or gap accounting",
        )
        accounts[cell].update(
            reserved=str(BUDGET),
            shares=order["shares"],
            ahead=str(ahead),
            known_fill=str(filled),
        )
    return dict(
        market=meta["slug"],
        cid=CID,
        cutoff=utc(END),
        signal=utc(signal["at"]),
        placed=utc(at),
        selected="No",
        tick=D("0.0001") * next(iter(orders.values()))["tick"],
        trade=trade,
        trade_row=TRADE,
        initial_ahead=str(initial),
        rise=utc(rise[0]),
        drop=utc(drop[0]),
        estimated_queue_empty=utc(drop[0] + NS),
        censored=utc(next(iter(censored.values()))["at"]),
        official_winner_at_cutoff=None,
        accounts=accounts,
        ledger_sha256=ledger_hash,
        segment_manifest=MANIFEST,
        source_sha256=hashes,
    )


if __name__ == "__main__":
    print(
        json.dumps(receipt(), ensure_ascii=False, indent=2, sort_keys=True, default=str)
    )
