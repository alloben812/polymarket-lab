"""Verify sports settlements with unknown execution volume against a sealed feed gap."""

from contextlib import closing
from decimal import Decimal as D
import json
import sqlite3

from .engine import BUDGET, CELLS
from .first_fill import ROOT, audit_rows, read_evidence, utc
from .first_uncertain_settlements import check
from .gap_1019 import GAP, GAP_SEGMENT, STOP as PREVIOUS_CUTOFF


STOP = 1796207820000000000  # 2026-12-02 10:37 UTC, exclusive.
CATALOG = "01796207760029408000.jsonl.zst"
SOURCES = [
    (("01796207340024634000.jsonl.zst", 33244), (CATALOG, 4292), (CATALOG, 4293)),
    (("01796207700034687000.jsonl.zst", 25149), (CATALOG, 4294), (CATALOG, 4295)),
]


def confirmed_shares(events, wire, market, placement, gap_ns):
    order = placement["body"]
    size, limit = D(order["shares"]), D(order["price"])
    known = D(0)
    seen = set()
    for row in events:
        p = row["body"]
        ref = (row["segment"], p["row"])
        trade = wire[ref]
        own = trade["asset_id"] == order["side"]
        level = D(trade["price"]) if own else 1 - D(trade["price"])
        volume, ahead = D(trade["size"]), D(p["ahead_before"])
        check(
            ref not in seen
            and trade["kind"] == "last_trade_price"
            and trade["condition_id"] == market["condition_id"]
            and trade["asset_id"] in market["tokens"]
            and trade["asset_id"] == p["token"]
            and trade["side"] == p["side"] == ("SELL" if own else "BUY")
            and trade["recv_ns"] == row["at"]
            and placement["at"] < row["at"] < gap_ns
            and D(p["level"]) / 10000 == level <= limit
            and volume == D(p["volume"])
            and ahead >= 0,
            "unverified source print",
        )
        fill = min(size - known, max(D(0), volume - ahead))
        check(D(p["fill"]) == fill, "quantity differs from recorded queue and print")
        known += fill
        seen.add(ref)
    return known


def receipt(
    *,
    start=PREVIOUS_CUTOFF,
    stop=STOP,
    sources=SOURCES,
    gap_ns=GAP,
    gap_segment=GAP_SEGMENT,
    gap_reason="no_receipts",
):
    wire, hashes = read_evidence(
        ROOT, [ref for triple in sources for ref in triple if ref is not None]
    )
    result = {}
    cash = {cell: D(0) for cell in CELLS}
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        check(
            db.execute("SELECT max(through) FROM segments").fetchone()[0] >= stop,
            "incomplete window",
        )
        pending_resolved = set(
            db.execute(
                """SELECT s.cid,s.cell FROM audit s JOIN audit g
             ON s.cid=g.cid AND s.cell=g.cell AND g.kind='censored' AND g.at_ns=?
             WHERE s.kind='settled' AND s.at_ns>=? AND s.at_ns<?""",
                (gap_ns, start, stop),
            )
        )
        for refs in sources:
            ws_ref, market_ref, settlement_ref = refs
            ws = wire[ws_ref] if ws_ref is not None else None
            market, settlement = wire[market_ref], wire[settlement_ref]
            cid, winner = market["condition_id"], market["winner_token"]
            check(
                market["closed"]
                and market["kind"] == "market"
                and settlement["kind"] == "settlement"
                and settlement["winner_token"] == winner
                and settlement["condition_id"] == cid
                and market["source_received_ms"] == settlement["source_received_ms"]
                and market["closed_ms"] == settlement["closed_ms"],
                "official sources disagree",
            )
            rows = audit_rows(db, cid, stop)
            if ws is None:
                check(
                    not any(
                        r["kind"] == "market_closed" and r["at"] < settlement["recv_ns"]
                        for r in rows
                    ),
                    "an earlier closure must be checked against its source",
                )
            else:
                check(
                    ws["kind"] == "market_resolved"
                    and ws["condition_id"] == cid
                    and ws["winner_token"] == winner,
                    "WebSocket outcome disagrees with Gamma",
                )
            check(
                not any(
                    r["kind"] in ("outcome_conflict", "payout_revoked") for r in rows
                ),
                "disputed outcome",
            )
            snapshot = json.loads(
                db.execute("SELECT body FROM markets WHERE cid=?", (cid,)).fetchone()[0]
            )
            print_refs = {
                (r["segment"], r["body"]["row"])
                for r in rows
                if r["kind"] == "eligible_print"
            }
            prints, print_hashes = read_evidence(ROOT, sorted(print_refs))
            hashes.update(print_hashes)
            states = {}
            for cell, (_, price, _) in CELLS.items():
                events = [r for r in rows if r["cell"] == cell]
                if [r["kind"] for r in events] == ["not_placed"]:
                    skipped = events[0]
                    reason = skipped["body"]["reason"]
                    if reason == "tick":
                        ticks = {
                            r["body"]["tick"]
                            for r in rows
                            if r["kind"] == "placed" and r["at"] == skipped["at"]
                        }
                        check(len(ticks) == 1, "no matching tick evidence")
                        tick = ticks.pop()
                        check(
                            tick > 0 and (price * 10000) % tick != 0,
                            "rejected limit conforms to the tick",
                        )
                    else:
                        check(reason == "capital", "unexpected rejection")
                    states[cell] = {
                        "decision_utc": utc(skipped["at"]),
                        "status": reason + "_skip",
                    }
                    continue
                check(
                    [r["kind"] for r in events if r["kind"] != "eligible_print"]
                    == ["placed", "censored", "settled"]
                    and all(r["kind"] == "eligible_print" for r in events[1:-2]),
                    "unexpected order history",
                )
                place, gap, paid = events[0], events[-2], events[-1]
                b, p = paid["body"], place["body"]
                known = confirmed_shares(events[1:-2], prints, market, place, gap_ns)
                pnl = known * (1 - price)
                release = BUDGET + pnl
                check(
                    (cid, cell) in pending_resolved
                    and place["at"] < gap["at"] == gap_ns
                    and gap["segment"] == gap_segment
                    and gap["body"]["reason"] == gap_reason
                    and paid["segment"] == refs[-1][0]
                    and paid["at"] == settlement["recv_ns"]
                    and b["closed_ms"] == market["closed_ms"]
                    and p["side"] == b["winner"] == winner
                    and b["uncertain"]
                    and D(p["price"]) == price
                    and D(gap["body"]["known_filled"]) == D(b["known_shares"]) == known
                    and D(b["known_pnl"]) == pnl,
                    f"uncertain winning order or paid amount differs: {cell}",
                )
                pending_resolved.remove((cid, cell))
                shares = D(p["shares"])
                live = snapshot["orders"][cell]
                if live["settled_ns"] == paid["at"] and snapshot["winner"] == winner:
                    check(
                        D(live["held_at_payment"]) == BUDGET
                        and D(live["cash_release_floor"])
                        == D(live["cash_paid"])
                        == release
                        and D(live["possible_fill_upper"]) == shares,
                        "cash projection mismatch",
                    )
                cash[cell] += BUDGET
                states[cell] = dict(
                    decision_utc=utc(place["at"]),
                    status="settled_unknown_volume",
                    known_shares=str(known) if known else "0",
                    upper_shares=str(shares),
                    known_pnl_usd=str(pnl) if pnl else "0",
                    cash_release_floor_usd=str(release) if pnl else str(BUDGET),
                )
            result[market["slug"]] = dict(
                winner=market["outcomes"][market["tokens"].index(winner)],
                official_close=utc(market["closed_ms"] * 10**6),
                ws_received=utc(ws["recv_ns"]) if ws is not None else None,
                catalog_received=utc(market["source_received_ms"] * 10**6),
                paper_settlement=utc(settlement["recv_ns"]),
                sources_zero_based=refs,
                accounts=states,
            )
            if print_refs:
                result[market["slug"]]["print_sources_zero_based"] = sorted(print_refs)
        check(not pending_resolved, "additional affected settlements in window")
    return dict(
        start_inclusive=utc(start),
        cutoff_exclusive=utc(stop),
        gap_utc=utc(gap_ns),
        markets=result,
        returned_reserve_usd={cell: str(v) for cell, v in cash.items()},
        segment_sha256=hashes,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2))
