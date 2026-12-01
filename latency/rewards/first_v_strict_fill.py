"""Verify the first V/P fill against the committed decision, sealed prints and five-minute book."""

from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json

from .age_spread import read_only
from .capture import records
from .quoter import HOME, ROOT, read
from .quoter_account import print_receipt
from .quoter_engine import MINUTE, capital_limit, initial_state, locked, step
from .quoter_store import unpack
from .quoter_variants import account_home, verify_decision
from .roster_hour_receipt import utc
from .trades import slot_path

TICK = 29935357
END = TICK + 7  # 10:44 UTC exclusive, after the five-minute mark
CID = "0x3a7661a4b181d38f3067775c136988b8b16b1df4ca36a7e52b62572495ba6f15"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def ledger():
    home = account_home(HOME, "V")
    start = read(home / "campaign.json")["start_minute"]
    state = initial_state(200)
    fill_rows, marks = [], []
    admissions = {"P": {}, "O": {}}
    raw_hashes = {}
    with closing(read_only(home / "paper.sqlite")) as db:
        db.execute("BEGIN")
        observed, reason, decision_blob = db.execute(
            "SELECT observed_ms,reason,payload FROM decisions WHERE minute=?", (TICK,)
        ).fetchone()
        d = verify_decision(db, TICK, decision_blob, observed, reason, "V")
        (row,) = [r for r in d["rows"] if r["cid"] == CID]
        require(reason == "sealed" and row["eligible"], "missing stamped decision")
        raw_hashes["decision_sha256"] = sha256(decision_blob).hexdigest()
        for t, packed_logs, packed_audit in db.execute(
            "SELECT minute,records,audit FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
            (start, END),
        ):
            require(t == start, "missing minute before cutoff")
            start += 1
            audit = unpack(packed_audit)
            logs = []
            for event in audit["inputs"]:
                if t == TICK and event["kind"] == "refresh":
                    require(
                        event["markets"] == d["rows"], "refresh differs from decision"
                    )
                    logs += step(state, event, admissions=admissions)
                    other = state["accounts"]["O"]
                    old = other["markets"][CID]
                    require(
                        old["qty"] == [0, 0]
                        and not old["uncertain"]
                        and locked(old) == 0,
                        "O already carries this market; a flat-pair reserve is invalid",
                    )
                    o_free = capital_limit(state, other) - sum(
                        locked(m) for m in other["markets"].values()
                    )
                else:
                    logs += step(state, event)
            require(logs == unpack(packed_logs), f"ledger differs at {t}")
            fill_rows += [r for r in logs if r["kind"] == "fill" and r["model"] == "P"]
            marks += [
                r
                for r in logs
                if r["kind"] == "markout" and r["model"] == "P" and r["cid"] == CID
            ]
            if t == TICK:
                raw_hashes["fill_minute_audit_sha256"] = sha256(
                    packed_audit
                ).hexdigest()
                raw_hashes["fill_minute_records_sha256"] = sha256(
                    packed_logs
                ).hexdigest()
                require(
                    audit["public_prints_available"]
                    and CID not in audit["unmatched_markets"],
                    "incomplete market print coverage",
                )
        require(start == END, "window not fully accounted")
    (fill,) = fill_rows
    (mark,) = marks
    require(
        fill["cid"] == CID
        and fill["fill_id"] == 1
        and fill["placed_ms"] == TICK * MINUTE
        and fill["outcome"] == 0
        and mark["fill_id"] == 1
        and mark["horizon_min"] == 5,
        "unexpected fill or mark",
    )
    require(
        admissions["P"][CID] == "quoted"
        and admissions["O"][CID] == "insufficient_free_capital",
        "admission changed",
    )

    return state, d, row, fill, mark, o_free, raw_hashes


def receipt():
    state, d, row, fill, mark, o_free, raw_hashes = ledger()
    snapshot = ROOT / "minutes" / f"{TICK}.jsonl.zst"
    raw_hashes["token_map_minute_sha256"] = sha256(snapshot.read_bytes()).hexdigest()
    with records(snapshot, skip_books=True) as batches:
        sources = [
            m
            for b in batches
            if b["type"] == "multi"
            for m in b["markets"]
            if m["condition_id"] == CID
        ]
    (meta,) = sources
    require(
        [v["token_id"] for v in meta["tokens"]] == row["tokens"]
        and [v["outcome"].lower() for v in meta["tokens"]] == ["yes", "no"],
        "ambiguous token map",
    )
    tape = print_receipt(ROOT, TICK)
    raw_hashes["print_minute_sha256"] = sha256(
        slot_path(ROOT, TICK).read_bytes()
    ).hexdigest()
    require(
        tape is not None
        and tape["complete"]
        and tape["bracket_older_s"] < TICK * 60
        and tape["bracket_latest_s"] >= (TICK + 1) * 60,
        "print minute not bracketed",
    )
    trades = [
        (i, r) for i, r in enumerate(reversed(tape["rewarded_prints"])) if r[1] == CID
    ]
    require(tape["counts"][CID] == len(trades), "missing market trade")
    limit = Decimal(str(fill["price"]))
    passing = []
    for i, (ts, _, token, side, price, size) in trades:
        outcome = row["tokens"].index(token)
        require(side in ("BUY", "SELL"), "unknown print side")
        yes_side = (side == "BUY" and outcome == 1) or (side == "SELL" and outcome == 0)
        p = Decimal(str(price))
        yes_price = 1 - p if side == "BUY" else p
        if (
            yes_side
            and TICK * 60 < ts < (TICK + 1) * 60
            and round(yes_price, 9) < limit
        ):
            passing.append(
                dict(
                    local_row_id=f"{TICK}-{i}",
                    time_utc=utc(ts * 1000),
                    token_outcome=("YES", "NO")[outcome],
                    taker_side=side,
                    price=price,
                    equivalent_yes_price=str(yes_price),
                    shares=size,
                )
            )
    require(bool(passing), "no strict YES-bid crossing in sealed public prints")
    trigger = passing[0]
    require(
        fill["trade_id"] == trigger["local_row_id"]
        and utc(fill["ts_ms"]) == trigger["time_utc"]
        and fill["print_size"] == trigger["shares"]
        and fill["price"] == row["yes_bid"]
        and fill["size"] == row["size"],
        "independent first strict print differs from recorded fill",
    )

    mark_path = ROOT / "minutes" / f"{mark['mark_observed_ms'] // MINUTE}.jsonl.zst"
    raw_hashes["mark_book_minute_sha256"] = sha256(mark_path.read_bytes()).hexdigest()
    with records(mark_path) as batches:
        (book,) = [
            b
            for packet in batches
            if packet["type"] == "books"
            and packet["received_ms"] == mark["mark_observed_ms"]
            for b in packet["books"]
            if b["asset_id"] == row["tokens"][0]
        ]
    bb = max(Decimal(str(x[0])) for x in book["bids"])
    ba = min(Decimal(str(x[0])) for x in book["asks"])
    mid = (bb + ba) / 2
    require(
        float(mid) == mark["mid"]
        and abs(float((mid - limit) * int(fill["size"])) - mark["pnl_usd"]) < 1e-9,
        "mark differs from sealed book",
    )
    require(CID not in state["settlements"], "unexpected resolution")
    require(
        len(passing) == len({r["local_row_id"] for r in passing})
        and any(r["shares"] >= fill["size"] for r in passing[1:]),
        "missing distinct later print of sufficient size",
    )
    return dict(
        cutoff_exclusive_utc=utc(END * MINUTE),
        market=meta["question"],
        cid=CID,
        yes_no_tokens=row["tokens"],
        intent_persisted_utc=utc(d["intent_persisted_ms"]),
        intent_sha256=d["intent_sha256"],
        quote_utc=utc(TICK * MINUTE),
        models=dict(
            P=dict(
                prior_fills=0,
                side="YES",
                size=fill["size"],
                limit=fill["price"],
                spent_usd=str(limit * int(fill["size"])),
                maker_fee_usd=fill["maker_fee_usd"],
                full_model_lot_minus_trigger_shares=str(
                    Decimal(str(fill["size"])) - Decimal(str(trigger["shares"]))
                ),
            ),
            O=dict(
                reason="insufficient_free_capital",
                free_usd=o_free,
                pair_bid_cost_usd=str(
                    Decimal(str(row["size"])) * (limit + Decimal(str(row["no_bid"])))
                ),
                required_flat_pair_reserve_usd=row["size"],
            ),
        ),
        market_print_rows=len(trades),
        tape_sealed_utc=utc(tape["sealed_at_ms"]),
        strict_price_crossings=passing,
        first_later_single_row_at_least_quote_size=next(
            r["local_row_id"] for r in passing[1:] if r["shares"] >= fill["size"]
        ),
        distinct_local_crossing_rows=len({r["local_row_id"] for r in passing}),
        venue_trade_ids_in_seal=False,
        exchange_transaction_count=None,
        mark_5min=dict(
            due_utc=utc(mark["due_ms"]),
            book_utc=utc(mark["mark_observed_ms"]),
            yes_bid=str(bb),
            yes_ask=str(ba),
            mid=str(mid),
            pnl_on_model_size_usd=str((mid - limit) * int(fill["size"])),
        ),
        position_at_cutoff=state["accounts"]["P"]["markets"][CID]["qty"],
        official_result_at_cutoff=None,
        hashes=raw_hashes,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False, allow_nan=False))
