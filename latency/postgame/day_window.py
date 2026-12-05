"""Report one receipt-time day of sports paper activity from the sealed consumer ledger."""

import argparse
from bisect import bisect_left
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
import json
import sqlite3
from time import time_ns

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .capture import WIRE, read_segment
from .engine import CELLS
from .first_day_audit import FIRST, Order
from .first_fill import utc
from .report import DAY
from .service import ROOT, credit_frame, empty_coverage

START = FIRST + DAY
END = START + DAY
FLOW = (
    "placements",
    "positive_prints",
    "shares_bought",
    "purchase_cost_usd",
    "newly_censored",
    "settlements",
    "settlements_with_known_shares",
    "known_wins",
    "known_losses",
    "uncertain_settlements",
    "settled_shares_bought_before_window",
    "settled_shares_bought_in_window",
    "redemption_on_known_shares_usd",
    "realized_known_pnl_usd",
    "shares_excluded_on_official_close",
    "excluded_shares_bought_before_window",
    "ambiguous_prints",
)


def coverage_at(folder, checkpoints, times, bound):
    """Cumulative event counts before bound and confirmed time clipped at the boundary."""
    index = bisect_left(times, bound)
    state = json.loads(checkpoints[index - 1][2]) if index else empty_coverage()
    last = times[index - 1] if index else None
    proof = checkpoints[index - 1][0] if index else None
    if index == len(times):
        return state, last, proof
    for name, _, _ in checkpoints[index:]:
        after = False
        for row in read_segment(folder / name):
            at = row["recv_ns"]
            if at < bound:
                credit_frame(state, row)
                last = at
            elif not after:
                previous = state["last_wire_ns"]
                # Local catalog rows do not establish coverage. A global gap or a
                # reconnect breaks the interval even if both receipts were nearby.
                if row["kind"] in WIRE or (
                    row["kind"] == "gap" and not row.get("condition_id")
                ):
                    probe = state.copy()
                    credit_frame(probe, row)
                    if (
                        previous is not None
                        and probe["confirmed_ns"] > state["confirmed_ns"]
                    ):
                        state["confirmed_ns"] += bound - previous
                    after = True
                elif previous is None or at - previous > 15_000_000_000:
                    after = True
        proof = name
        if after:
            break
    return state, last, proof


def last_wire_before_end(root, state, checkpoints, times):
    if state["last_wire_ns"] is not None:
        return state["last_wire_ns"]
    # A global gap clears the active-link cursor. Verify its since_ns against
    # an actual sealed wire row; a legacy/local-only timestamp is not evidence.
    gap = state.get("last_gap_ns")
    if gap is not None:
        i = bisect_left(times, gap)
        if i < len(times):
            matched = False
            for row in read_segment(root / "segments" / checkpoints[i][0]):
                if row["recv_ns"] == gap and row["kind"] in WIRE:
                    matched = True
            if matched:
                return gap
    return None


def snapshot(orders):
    by_cell = {
        cell: dict(
            live_orders=0,
            censored_or_ambiguous_unsettled_orders=0,
            positions_with_known_shares=0,
            known_shares=D(0),
            known_cost_usd=D(0),
        )
        for cell in CELLS
    }
    for (cell, _), order in orders.items():
        if order.state == "settled":
            continue
        row = by_cell[cell]
        row["live_orders"] += order.state == "open"
        row["censored_or_ambiguous_unsettled_orders"] += order.uncertain
        row["positions_with_known_shares"] += order.shares > 0
        row["known_shares"] += order.shares
        row["known_cost_usd"] += order.shares * order.price
    return by_cell


def economics(db, first, start, end, last_segment):
    orders, carry_shares = {}, {}
    flows = {
        cell: {name: Counter(dict.fromkeys(FLOW, 0)) for name in ("carried", "new")}
        for cell in CELLS
    }
    skips = Counter()
    conflicts = {cell: {} for cell in CELLS}
    for cell, cid, at in db.execute(
        """SELECT p.cell,p.cid,min(c.at_ns) FROM audit c JOIN audit p ON p.cid=c.cid
        AND (c.cell IS NULL OR c.cell=p.cell) WHERE c.kind IN ('outcome_conflict','payout_revoked')
        AND p.kind='placed' AND c.at_ns<? AND p.at_ns<? AND c.segment<=? AND p.segment<=?
        GROUP BY p.cell,p.cid""",
        (end, end, last_segment, last_segment),
    ):
        conflicts[cell][cid] = utc(at)
    # A placement is unique per market and model. Audit timers can be written
    # on arrival of the next sealed frame, but their recorded time governs the day.
    query = """SELECT at_ns,cell,cid,kind,body FROM audit
        WHERE at_ns>=? AND at_ns<? AND segment<=?
        AND cell IS NOT NULL ORDER BY at_ns,seq"""
    for is_day, left, right in ((False, first, start), (True, start, end)):
        if is_day:
            opening = snapshot(orders)
            carry_shares = {key: order.shares for key, order in orders.items()}
        for _, cell, cid, kind, raw in db.execute(query, (left, right, last_segment)):
            if conflicts[cell]:
                continue
            body = json.loads(raw)
            if kind == "not_placed":
                if is_day and body["reason"] == "capital":
                    skips[cell] += 1
                continue
            key = cell, cid
            flow = (
                flows[cell]["carried" if key in carry_shares else "new"]
                if is_day
                else Counter()
            )
            if kind == "placed":
                if key in orders:
                    raise ValueError(f"Duplicate placement: {key}")
                orders[key] = Order(body["side"], D(body["price"]), D(body["shares"]))
                flow["placements"] += 1
                continue
            order = orders[key]
            if kind == "late_official_close":
                excluded = D(body["excluded_shares"])
                if not 0 <= excluded <= order.shares:
                    raise ValueError("Incorrect official close adjustment")
                order.shares -= excluded
                if key in carry_shares:
                    # Official closure removes the latest fills first.
                    prior_excluded = max(D(0), carry_shares[key] - order.shares)
                    carry_shares[key] -= prior_excluded
                    flow["excluded_shares_bought_before_window"] += prior_excluded
                flow["shares_excluded_on_official_close"] += excluded
                continue
            if kind in ("incomplete_trade", "ambiguous_same_token_trade"):
                order.uncertain = True
                flow["ambiguous_prints"] += 1
                continue
            before = order.shares
            uncertain = order.uncertain
            order.apply(kind, body)
            order.uncertain |= uncertain
            if kind == "eligible_print" and order.shares > before:
                qty = order.shares - before
                flow["positive_prints"] += 1
                flow["shares_bought"] += qty
                flow["purchase_cost_usd"] += order.price * qty
            elif kind == "censored":
                flow["newly_censored"] += 1
            elif kind == "settled":
                old_qty = carry_shares.get(key, D(0))
                flow["settlements"] += 1
                flow["settlements_with_known_shares"] += order.shares > 0
                flow["known_wins"] += order.pnl > 0
                flow["known_losses"] += order.pnl < 0
                flow["uncertain_settlements"] += order.uncertain
                flow["settled_shares_bought_before_window"] += old_qty
                flow["settled_shares_bought_in_window"] += order.shares - old_qty
                flow["redemption_on_known_shares_usd"] += (
                    order.shares if body["winner"] == order.side else 0
                )
                flow["realized_known_pnl_usd"] += order.pnl
    closing_state = snapshot(orders)
    cells = {}
    for cell in sorted(CELLS):
        if conflicts[cell]:
            cells[cell] = dict(
                economics_status="withheld_official_outcome_conflict",
                markets_and_first_conflict_utc=conflicts[cell],
            )
        else:
            cells[cell] = dict(
                economics_status="observed",
                opening=opening[cell],
                closing=closing_state[cell],
                capital_skips_in_window=skips[cell],
                **flows[cell],
            )
    return cells


def report(root=ROOT, *, last_segment=None, start=START, end=END, first=FIRST):
    if not first <= start < end:
        raise ValueError("Invalid receipt-time window")
    with closing(
        sqlite3.connect(
            (root / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        checkpoints = db.execute(
            """SELECT s.id,s.through,m.state FROM segments s
            JOIN capture_meter m ON m.name=s.id WHERE (? IS NULL OR s.id<=?) ORDER BY s.id""",
            (last_segment, last_segment),
        ).fetchall()
        if last_segment is not None and (
            not checkpoints or checkpoints[-1][0] != last_segment
        ):
            raise ValueError("Requested segment is not sealed and accounted")
        times = [row[1] for row in checkpoints]
        if (
            not times
            or times != sorted(times)
            or json.loads(checkpoints[-1][2])["first_book_ns"] != first
        ):
            raise ValueError("Missing or incompatible sealed capture checkpoints")
        before_window = times[-1] < start
        if before_window and time_ns() < end:
            raise ValueError(
                "Sealed capture has not reached the start of the requested day "
                "and the window has not ended"
            )
        left, _, left_proof = coverage_at(root / "segments", checkpoints, times, start)
        right, last, right_proof = coverage_at(
            root / "segments", checkpoints, times, end
        )
        wire = last_wire_before_end(root, right, checkpoints, times)
        closed = times[-1] >= end
        proof_end = (
            checkpoints[bisect_left(times, end)][0] if closed else checkpoints[-1][0]
        )
        cells = economics(db, first, start, end, proof_end)
    tail_start = max(start, times[-1])
    tail = max(0, end - tail_start)
    missing_window = {}
    if before_window:
        # Both cumulative snapshots come from the same pre-window checkpoint.
        # Preserve the last ledger state while identifying its age and coverage.
        missing_window = dict(
            calendar_window_complete=True,
            last_sealed_event_in_window_ns=None,
        )
        left_proof = right_proof = None
        for name, cell in cells.items():
            if cell["economics_status"] == "observed":
                cells[name] = dict(
                    economics_status="unknown_no_window_coverage",
                    last_observed_state=cell["opening"],
                    opening=None,
                    closing=None,
                    realized_pnl_usd=None,
                    recorded=dict(
                        capital_skips_in_window=cell["capital_skips_in_window"],
                        carried=cell["carried"],
                        new=cell["new"],
                    ),
                )
    counts = {
        k: right[k] - left[k] for k in ("books", "prints", "gaps", "confirmed_ns")
    }
    return dict(
        start_inclusive_ns=start,
        end_exclusive_ns=end,
        start_utc=utc(start),
        end_utc=utc(end),
        elapsed_window_complete=closed,
        last_sealed_event_before_end_ns=last,
        unsealed_tail_ns=tail,
        unsealed_tail_after_utc=utc(tail_start) if tail else None,
        last_confirmed_wire_ns=wire,
        last_confirmed_wire_utc=utc(wire) if wire is not None else None,
        end_minus_last_confirmed_wire_ns=end - wire if wire is not None else None,
        last_wire_status="verified" if wire is not None else "unknown_after_gap",
        capture=counts,
        unconfirmed_within_observed_span_ns=end - start - tail - counts["confirmed_ns"],
        coverage_boundary_segments=[left_proof, right_proof],
        ledger_through_segment=proof_end,
        cells=cells,
        **missing_window,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--day",
        type=int,
        default=2,
        help="day counted from the first direct book (default: 2)",
    )
    cli.add_argument(
        "--last-segment",
        help="last sealed and accounted file to include, for a fixed partial report",
    )
    args = cli.parse_args()
    if args.day < 1:
        cli.error("--day must be at least 1")
    start = FIRST + (args.day - 1) * DAY
    with transfer_lock(DATA):
        print(
            json.dumps(
                report(last_segment=args.last_segment, start=start, end=start + DAY),
                sort_keys=True,
                indent=2,
                default=str,
            )
        )
