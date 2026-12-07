"""Follow the first sports day's paper orders in a pinned, read-only audit ledger."""

import argparse
from contextlib import closing
from decimal import Decimal
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from .engine import CELLS
from .first_day_audit import END, FIRST, Order
from .service import ROOT


def members(keys):
    by_cell = {cell: [] for cell in sorted(CELLS)}
    for cell, cid in sorted(keys):
        by_cell[cell].append(cid)
    cids = sorted({cid for group in by_cell.values() for cid in group})
    return dict(
        order_count=sum(map(len, by_cell.values())),
        market_count=len(cids),
        cids=cids,
        by_cell=by_cell,
    )


def snapshot(orders, conflicts):
    bought = {key for key, o in orders.items() if o.shares > 0}
    unknown = {key for key, o in orders.items() if o.uncertain}
    settled = {
        key
        for key, o in orders.items()
        if o.state == "settled" and key[1] not in conflicts
    }
    cells = {}
    for cell in sorted(CELLS):
        confirmed = [orders[k] for k in sorted(bought) if k[0] == cell]
        paid = [orders[k] for k in sorted(bought & settled) if k[0] == cell]
        cells[cell] = dict(
            confirmed_shares=str(sum((o.shares for o in confirmed), Decimal(0))),
            officially_settled_confirmed_shares=str(
                sum((o.shares for o in paid), Decimal(0))
            ),
            realized_pnl_on_confirmed_shares_usd=str(
                sum((o.pnl for o in paid), Decimal(0))
            ),
        )
    return dict(
        placed=members(orders),
        confirmed_purchase=members(bought),
        execution_size_unknown=members(unknown),
        bought_and_size_unknown=members(bought & unknown),
        cids_bought_and_size_unknown_across_models=sorted(
            {cid for _, cid in bought} & {cid for _, cid in unknown}
        ),
        official_settlement=members(settled),
        purchase_without_valid_settlement=members(bought - settled),
        confirmed_loss=members(k for k in settled if orders[k].pnl < 0),
        conflicted_market_cids=sorted(conflicts.intersection(cid for _, cid in orders)),
        cells=cells,
    )


def apply_order_event(order, kind, body):
    if kind in ("incomplete_trade", "ambiguous_same_token_trade"):
        order.uncertain = True
    elif kind == "late_official_close":
        excluded = Decimal(body["excluded_shares"])
        if not 0 <= excluded <= order.shares:
            raise ValueError("Invalid official close adjustment")
        order.shares -= excluded
    elif kind == "payout_revoked":
        if order.state != "settled" or order.pnl != Decimal(body["former_net"]):
            raise ValueError("Revocation differs from the recorded settlement")
        order.state = "revoked"
    else:
        if kind == "settled" and (
            not body.get("winner") or body.get("closed_ms") is None
        ):
            raise ValueError("Missing official outcome or close time")
        # An ordinary end can follow an ambiguous print. Keep that earlier uncertainty.
        was_uncertain = order.uncertain
        order.apply(kind, body)
        order.uncertain |= was_uncertain


def capital_reversals(db, last_segment, end_ns, cohort):
    """A paid credit can have funded later placements before it was revoked."""
    reversals, earliest = [], {}
    for at, seq, segment, cell, cid, raw, paid_at in db.execute(
        """SELECT r.at_ns,r.seq,r.segment,r.cell,r.cid,r.body,
                (SELECT s.at_ns FROM audit s WHERE s.cell=r.cell AND s.cid=r.cid
                 AND s.kind='settled' AND s.segment<=r.segment AND s.seq<r.seq
                 ORDER BY s.seq DESC LIMIT 1)
           FROM audit r WHERE r.kind='payout_revoked' AND r.segment<=? AND r.at_ns<?
           ORDER BY r.seq""",
        (last_segment, end_ns),
    ):
        paid = Decimal(json.loads(raw)["former_paid"])
        if paid < 0 or paid_at is None or paid_at > at:
            raise ValueError("Cannot match revoked cash to the original settlement")
        if paid > 0:
            earliest[cell] = min(earliest.get(cell, paid_at), paid_at)
            reversals.append(
                dict(
                    cell=cell,
                    cid=cid,
                    former_paid_usd=str(paid),
                    credited_ns=paid_at,
                    revoked_ns=at,
                    seq=seq,
                    segment=segment,
                )
            )
    dependent = set()
    if earliest:
        for cell, cid, at in db.execute(
            "SELECT cell,cid,at_ns FROM audit WHERE kind='placed' AND segment<=? AND at_ns>=? AND at_ns<?",
            (last_segment, min(earliest.values()), end_ns),
        ):
            if cell in earliest and at >= earliest[cell]:
                dependent.add((cell, cid))
    return dict(
        reversed_positive_credits=reversals,
        potentially_dependent_placements=members(dependent),
        conditional_first_day_orders=members(dependent.intersection(cohort)),
    )


def report(last_segment, end_exclusive_ns, *, root=ROOT):
    if end_exclusive_ns < END:
        raise ValueError("Observation ends before the first day is complete")
    uri = (root / "paper.sqlite").resolve().as_uri() + "?mode=ro"
    orders, conflicts, late_events = {}, set(), []
    late_winners, revoked = {}, set()
    with transfer_lock(root.parent), closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        checkpoint = db.execute(
            """SELECT s.through,s.sha,m.state FROM segments s
               JOIN capture_meter m ON s.id=m.name WHERE s.id=?""",
            (last_segment,),
        ).fetchone()
        if checkpoint is None:
            raise ValueError("Requested segment is not sealed and accounted")
        through, digest, state = checkpoint
        if json.loads(state)["first_book_ns"] != FIRST or through < END:
            raise ValueError("Checkpoint does not cover the first day's endpoint")

        def first_crossing(end):
            row = db.execute(
                """SELECT s.id FROM segments s JOIN capture_meter m ON s.id=m.name
                   WHERE s.id<=? AND s.through>=? ORDER BY s.id LIMIT 1""",
                (last_segment, end),
            ).fetchone()
            return row[0] if row else last_segment

        first_day_segment = first_crossing(END)
        observed_segment = first_crossing(end_exclusive_ns)
        for followup, limit, stop in (
            (False, first_day_segment, END),
            (True, observed_segment, end_exclusive_ns),
        ):
            first_day_cids = {cid for _, cid in orders}
            rows = db.execute(
                """SELECT at_ns,seq,segment,cell,cid,kind,body FROM audit
                   WHERE at_ns>=? AND at_ns<? AND segment<=?
                     AND (?=0 OR segment>? OR at_ns>=?)
                     AND ((cell IS NOT NULL AND kind!='not_placed') OR kind='outcome_conflict')
                   ORDER BY segment,seq""",
                (FIRST, stop, limit, followup, first_day_segment, END),
            )
            for at, seq, segment, cell, cid, kind, raw in rows:
                key = cell, cid
                new_evidence = False
                if kind == "outcome_conflict":
                    if followup and cid not in first_day_cids:
                        continue
                    conflicts.add(cid)
                elif kind == "placed":
                    if key in orders:
                        raise ValueError("Duplicate placement in first-day cohort")
                    if not followup:
                        if cell not in CELLS:
                            raise ValueError("Unknown model")
                        b = json.loads(raw)
                        orders[key] = Order(
                            b["side"], Decimal(b["price"]), Decimal(b["shares"])
                        )
                    continue
                elif key in orders:
                    body = json.loads(raw)
                    was_uncertain = orders[key].uncertain
                    apply_order_event(orders[key], kind, body)
                    new_evidence = (
                        (kind == "eligible_print" and Decimal(body["fill"]) > 0)
                        or kind == "censored"
                        or (not was_uncertain and orders[key].uncertain)
                    )
                    if followup and kind == "settled":
                        late_winners[key] = body["winner"]
                    if followup and kind == "payout_revoked":
                        revoked.add(key)
                elif followup:
                    continue
                else:
                    raise ValueError("Order event without a first-day placement")
                if followup and (
                    new_evidence
                    or at < END
                    or kind
                    in (
                        "settled",
                        "payout_revoked",
                        "outcome_conflict",
                        "late_official_close",
                    )
                ):
                    late_events.append(
                        dict(
                            at_ns=at,
                            effective_before_first_day_end=at < END,
                            seq=seq,
                            segment=segment,
                            cell=cell,
                            cid=cid,
                            kind=kind,
                            body=json.loads(raw),
                        )
                    )
            if not followup:
                first_day = snapshot(orders, conflicts)
                first_day_purchases = {
                    key for key, order in orders.items() if order.shares > 0
                }
        capital = capital_reversals(db, observed_segment, end_exclusive_ns, orders)
    valid_late = {
        key
        for key in late_winners
        if key[1] not in conflicts and orders[key].state == "settled"
    }
    positive_late = {key for key in valid_late if orders[key].shares > 0}
    amounts = {}
    for cell in sorted(CELLS):
        keys = [key for key in sorted(positive_late) if key[0] == cell]
        amounts[cell] = dict(
            confirmed_shares=str(sum((orders[k].shares for k in keys), Decimal(0))),
            purchase_cost_usd=str(
                sum((orders[k].shares * orders[k].price for k in keys), Decimal(0))
            ),
            redemption_on_confirmed_shares_usd=str(
                sum(
                    (
                        orders[k].shares
                        for k in keys
                        if orders[k].side == late_winners[k]
                    ),
                    Decimal(0),
                )
            ),
            realized_pnl_on_confirmed_shares_usd=str(
                sum((orders[k].pnl for k in keys), Decimal(0))
            ),
        )
    return dict(
        cohort_start_ns=FIRST,
        cohort_end_exclusive_ns=END,
        observation_end_exclusive_ns=end_exclusive_ns,
        last_segment=last_segment,
        segment_engine_sha256=digest,
        segment_through_ns=through,
        first_day_through_segment=first_day_segment,
        observation_through_segment=observed_segment,
        semantics=dict(
            audit_time="Effective audit.at_ns in accounted segments, ordered by segment and seq. A gap may be backdated within a boundary segment; the audit alone cannot establish its exact receipt time.",
            checkpoint="SHA-256 is the engine digest of the named last segment only. Its through time and the unsealed tail measure cursor progress. Use day_window for actual wire coverage.",
            execution_size_unknown="Persistent model flag for uncertain execution, including orders whose possible quantity a later official close may reduce to zero.",
            amounts="Redemption covers confirmed winning shares only and excludes the return of unused collateral. P/L on recorded shares is conditional for placements identified under capital_reversals; no counterfactual balance is inferred.",
        ),
        checkpoint_reaches_observation_end=through >= end_exclusive_ns,
        unsealed_tail_ns=max(0, end_exclusive_ns - through),
        valid_late_settlement=members(valid_late),
        late_settlement_positive_confirmed_shares=members(positive_late),
        late_settlement_purchase_confirmed_on_first_day=members(
            positive_late & first_day_purchases
        ),
        late_settlement_zero_confirmed_shares=members(valid_late - positive_late),
        late_settlement_amounts_by_cell=amounts,
        capital_reversals=capital,
        late_payout_revoked=members(revoked),
        first_day=first_day,
        late_events=late_events,
        as_observed=snapshot(orders, conflicts),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--last-segment",
        required=True,
        help="inclusive name of the sealed consumer checkpoint",
    )
    cli.add_argument(
        "--end-exclusive-ns",
        type=int,
        required=True,
        help="exclusive receipt-clock UTC nanoseconds",
    )
    args = cli.parse_args()
    print(
        json.dumps(
            report(args.last_segment, args.end_exclusive_ns), sort_keys=True, indent=2
        )
    )
