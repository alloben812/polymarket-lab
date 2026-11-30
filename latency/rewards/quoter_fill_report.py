"""Read sealed paper receipts at the report boundary. A sampled band is one market-minute."""

from collections import Counter

from .quoter_engine import MINUTE
from .quoter_store import unpack


def band_stats(quote_samples):
    counts = Counter()
    for sample in quote_samples.values():
        yes, no, positive_score = sample if sample else (None, None, False)
        if yes is True or no is True or positive_score:
            counts["any_in"] += 1
        elif yes is False and no is False:
            counts["all_out"] += 1
        else:
            counts["unknown_any"] += 1
        if yes is None or no is None:
            counts["unknown_pair"] += 1
        elif yes and no:
            counts["both_in"] += 1
        elif yes or no:
            counts["one_in"] += 1
        else:
            counts["neither_in"] += 1
    known = counts["any_in"] + counts["all_out"]
    return dict(
        sampled_target_offset_ms=30000,
        quoted_market_minutes=len(quote_samples),
        classified_any_market_minutes=known,
        any_in=counts["any_in"],
        unknown_any=counts["unknown_any"],
        fraction_any_among_classified=counts["any_in"] / known if known else None,
        both_in=counts["both_in"],
        one_in=counts["one_in"],
        neither_in=counts["neither_in"],
        unknown_pair=counts["unknown_pair"],
    )


def first_resolution(resolutions, event):
    cid = event["cid"]
    applied = event["ts_ms"]
    observed = event.get("observed_ms", applied)
    if event["yes_payout"] not in (0, 1) or observed > applied:
        raise ValueError("invalid resolution in sealed audit")
    if cid not in resolutions or applied < resolutions[cid]["applied_ms"]:
        resolutions[cid] = dict(
            yes_payout=event["yes_payout"], observed_ms=observed, applied_ms=applied
        )


def fill_row(fill, mark, resolution, end_ms):
    price, size = fill["price"], fill["size"]
    due = (fill["ts_ms"] + 121 * MINUTE - 1) // MINUTE * MINUTE
    if mark and mark["pnl_usd"] is not None:
        mark_status = "known"
    elif due < end_ms:
        mark_status = "missing"
    else:
        mark_status = "pending"
    fee = fill["maker_fee_usd"]
    mark_pnl = mark["pnl_usd"] - fee if mark_status == "known" else None
    mark_ms = mark.get("mark_observed_ms") if mark else None
    mid = mark.get("mid") if mark else None
    marked_price = None if mid is None else mid if fill["outcome"] == 0 else 1 - mid
    terminal = dict(status="unobserved", pnl_usd=None)
    if resolution:
        payout = resolution["yes_payout"]
        unit = payout if fill["outcome"] == 0 else 1 - payout
        terminal = dict(
            status="known",
            **resolution,
            payout_per_share=unit,
            pnl_usd=size * (unit - price) - fee,
        )
    return dict(
        cid=fill["cid"],
        fill_id=fill["fill_id"],
        fill_ms=fill["ts_ms"],
        outcome=fill["outcome"],
        size=size,
        price=price,
        maker_fee_usd=fee,
        at_120m=dict(
            status=mark_status,
            due_ms=due,
            source=mark["source"] if mark else None,
            observed_ms=mark_ms,
            elapsed_fill_to_mark_ms=mark_ms - fill["ts_ms"]
            if mark_ms is not None
            else None,
            observed_price_for_bought_side=marked_price,
            pnl_usd=mark_pnl,
        ),
        at_resolution=terminal,
    )


def prior_fills(db, start, campaign_start, models, resolutions):
    """Find earlier fills only for observations maturing in this window.

    Only settlement and overdue marks can need history older than the 120m horizon.
    Read compact record blobs; earlier audits include large book snapshots.
    """
    later_marks = {
        (name, fid): mark
        for name, m in models.items()
        for (fid, horizon), mark in m["markouts"].items()
        if horizon == 120 and fid not in m["fills"]
    }
    if not (resolutions or later_marks) or start == campaign_start:
        return
    earliest = (
        campaign_start
        if resolutions
        else max(
            campaign_start,
            min(mark["due_ms"] // MINUTE - 121 for mark in later_marks.values()),
        )
    )
    for (packed,) in db.execute(
        "SELECT records FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
        (earliest, start),
    ):
        for r in unpack(packed):
            name, fid, cid = r["model"], r.get("fill_id"), r["cid"]
            if r["kind"] == "fill" and (
                cid in resolutions or (name, fid) in later_marks
            ):
                models[name]["prior_fills"][fid] = r


def fill_assessments(m, resolutions, end):
    end_ms = end * MINUTE
    current = [
        fill_row(f, m["markouts"].get((fid, 120)), resolutions.get(f["cid"]), end_ms)
        for fid, f in m["fills"].items()
    ]
    followups = []
    for fid, f in m["prior_fills"].items():
        mark = m["markouts"].get((fid, 120))
        terminal = resolutions.get(f["cid"])
        row = fill_row(f, mark, terminal, end_ms)
        # Each follow-up reports only the valuations observed in this period.
        if not mark:
            row.pop("at_120m")
        if not terminal:
            row.pop("at_resolution")
        followups.append(row)
    return dict(current=current, matured_prior_fills=followups)


def valuation_totals(rows, field):
    observations = [row[field] for row in rows if field in row]
    known = [item["pnl_usd"] for item in observations if item["status"] == "known"]
    return dict(
        receipts=len(observations),
        known=len(known),
        pending=sum(v["status"] == "pending" for v in observations),
        unobserved=sum(v["status"] == "unobserved" for v in observations),
        missing=sum(v["status"] == "missing" for v in observations),
        known_pnl_usd=sum(known) if known else None,
        known_losses_usd=sum(min(0, value) for value in known) if known else None,
    )
