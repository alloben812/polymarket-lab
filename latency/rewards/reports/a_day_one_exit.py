"""Observe bids received before A's 24-hour boundary in the file sealed 182 ms later."""

from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
from math import fsum, isclose

from pmlab.fees import market_rate
from latency.rewards.age_spread import read_only
from latency.rewards.capture import ROOT, records
from latency.rewards.exit_depth import exit_books, sweep
from latency.rewards.quoter_probe import read_receipt, read_sample, receipt_path
from latency.rewards.quoter_selection import read_snapshot
from latency.rewards.quoter_store import unpack

END = 29_936_051
TICK = END - 1
CUTOFF = END * 60_000


def audit():
    home = ROOT / "quoter"
    with closing(read_only(home / "paper.sqlite")) as db:
        row = db.execute(
            "select audit,records from accounted where minute=?", (TICK,)
        ).fetchone()
        if not row:
            raise ValueError("The last minute of A has not been accounted yet")
        accounts = unpack(row[0])["summary"]
        assert not any(r["kind"] == "fill" for r in unpack(row[1]))
        gap_records = unpack(
            db.execute(
                "select records from accounted where minute=?", (29935607,)
            ).fetchone()[0]
        )
    targets = {
        p["cid"] for account in accounts.values() for p in account["open_inventory"]
    }
    strict_books, _ = exit_books(ROOT, END, targets)
    tape = ROOT / "minutes" / f"{TICK}.jsonl.zst"
    slot = ROOT / "slots" / f"{TICK}.json"
    seal = json.loads(slot.read_bytes())
    assert tape.stat().st_size == seal["bytes"] and seal["finished_ms"] == CUTOFF + 182
    snap = read_snapshot(tape, TICK, seal["finished_ms"], watch=targets)
    rates = defaultdict(set)
    with records(tape, skip_books=True) as packets:
        for packet in packets:
            if packet["type"] == "gamma" and packet["received_ms"] < CUTOFF:
                for market in packet["markets"]:
                    cid, rate = market["conditionId"], market_rate(market)
                    if cid in targets and rate is not None:
                        rates[cid].add(rate)
    probe = read_receipt(home, TICK)
    targeted = read_sample(home, TICK)
    assert not strict_books and not (set(targeted) & targets)
    result = {}
    for model, account in accounts.items():
        positions = []
        totals = Counter()
        for p in sorted(account["open_inventory"], key=lambda p: p["cid"]):
            cid, cost = p["cid"], p["cost_usd"]
            yes, no = p["yes_shares"], p["no_shares"]
            assert not (yes and no)  # opposite shares have already merged
            qty = yes + no
            assert qty > 0 or cost == 0
            side = "yes" if yes else "no"
            item = dict(
                cid=cid, shares=qty, cost_usd=cost, outcome=side if qty else None
            )
            book = snap["markets"].get(cid, {})
            priced = gross = 0
            fee = None
            if p["uncertain"]:
                item["status"] = "unknown_execution"
                relevant = [
                    r for r in gap_records if r["cid"] == cid and r["model"] == model
                ]
                (quote,) = [r for r in relevant if r["kind"] == "quote"]
                (gap,) = [r for r in relevant if r["kind"] == "gap"]
                assert quote["ts_ms"] <= gap["ts_ms"] and quote["live"] == [True, True]
                item.update(
                    gap_ms=gap["ts_ms"],
                    reserved_usd=quote["reserved_usd"],
                    bid_prices_yes_no=quote["prices"],
                    shares_each=quote["size"],
                )
            elif side + "_book" not in book:
                item["status"] = "missing_book"
            else:
                assert (
                    book["book_valid"]
                    and TICK * 60_000
                    <= book["book_first_ms"]
                    <= book["book_ms"]
                    < CUTOFF
                )
                rate = next(iter(rates[cid])) if len(rates[cid]) == 1 else None
                view = sweep(book[side + "_book"], qty, rate)
                priced, gross, fee = (
                    view[k]
                    for k in (
                        "priced_shares",
                        "priced_gross_proceeds_usd",
                        "priced_taker_fee_usd",
                    )
                )
                item.update(
                    status=view["status"],
                    token=book[side + "_book"]["asset_id"],
                    first_ms=book["book_first_ms"],
                    book_ms=book["book_ms"],
                    levels=view["depth_used"],
                    fee_rate=rate,
                )
            item.update(shares_with_price=priced, gross_usd=gross, fee_usd=fee)
            covered_cost = cost
            if priced != qty:
                covered_cost = cost * priced / qty
            totals.update(
                dict(
                    priced_shares=priced,
                    unpriced_known_shares=qty - priced,
                    priced_cost_usd=covered_cost,
                    unpriced_known_cost_usd=cost - covered_cost,
                    gross_usd=gross,
                    shares_with_known_fee=priced if fee is not None else 0,
                )
            )
            positions.append(item)
        assert isclose(
            fsum(p["cost_usd"] for p in positions), account["inventory_cost_usd"]
        )
        result[model] = dict(
            positions=positions,
            totals={k: round(v, 9) for k, v in totals.items()},
            locked_minus_known_cost_usd=account["locked_usd"]
            - account["inventory_cost_usd"],
        )
    return dict(
        cutoff_ms=CUTOFF,
        slot_finished_ms=seal["finished_ms"],
        strict_held_books=len(strict_books),
        probe_received_ms=probe["received_ms"],
        probe_valid_pairs=len(targeted),
        accounts=result,
        sha256={
            p.name: sha256(p.read_bytes()).hexdigest()
            for p in (tape, slot, receipt_path(home, TICK))
        },
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
