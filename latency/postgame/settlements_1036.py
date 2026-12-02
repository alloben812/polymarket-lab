"""Verify the two uncertain 10:36 settlements from the 10:19 sports-feed gap."""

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


def receipt(*, start=PREVIOUS_CUTOFF, stop=STOP, sources=SOURCES):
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
                (GAP, start, stop),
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
            states = {}
            for cell, (_, price, _) in CELLS.items():
                events = [r for r in rows if r["cell"] == cell]
                if [r["kind"] for r in events] == ["not_placed"]:
                    check(
                        events[0]["body"]["reason"] == "capital", "unexpected rejection"
                    )
                    states[cell] = {
                        "decision_utc": utc(events[0]["at"]),
                        "status": "capital_skip",
                    }
                    continue
                check(
                    [r["kind"] for r in events] == ["placed", "censored", "settled"],
                    "unexpected order history",
                )
                place, gap, paid = events
                b, p = paid["body"], place["body"]
                check(
                    (cid, cell) in pending_resolved
                    and place["at"] < gap["at"] == GAP
                    and gap["segment"] == GAP_SEGMENT
                    and gap["body"]["reason"] == "no_receipts"
                    and paid["segment"] == refs[-1][0]
                    and paid["at"] == settlement["recv_ns"]
                    and b["closed_ms"] == market["closed_ms"]
                    and p["side"] == b["winner"] == winner
                    and b["uncertain"]
                    and D(p["price"]) == price
                    and D(gap["body"]["known_filled"])
                    == D(b["known_shares"])
                    == D(b["known_pnl"])
                    == 0,
                    f"uncertain winning order or paid amount differs: {cell}",
                )
                pending_resolved.remove((cid, cell))
                shares = D(p["shares"])
                live = snapshot["orders"][cell]
                if live["settled_ns"] == paid["at"] and snapshot["winner"] == winner:
                    check(
                        D(live["held_at_payment"])
                        == D(live["cash_release_floor"])
                        == D(live["cash_paid"])
                        == BUDGET
                        and D(live["possible_fill_upper"]) == shares,
                        "cash projection mismatch",
                    )
                cash[cell] += BUDGET
                states[cell] = dict(
                    decision_utc=utc(place["at"]),
                    status="settled_unknown_volume",
                    known_shares="0",
                    upper_shares=str(shares),
                    known_pnl_usd="0",
                    cash_release_floor_usd=str(BUDGET),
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
        check(not pending_resolved, "additional affected settlements in window")
    return dict(
        start_inclusive=utc(start),
        cutoff_exclusive=utc(stop),
        gap_utc=utc(GAP),
        markets=result,
        returned_reserve_usd={cell: str(v) for cell, v in cash.items()},
        segment_sha256=hashes,
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), sort_keys=True, indent=2))
