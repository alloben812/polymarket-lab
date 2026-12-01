"""Reproduce the first 23 football hours from local sealed receipts."""

from hashlib import sha256
import json

from ..report import (
    DATA,
    LIST_SHA,
    SOURCE,
    deciding_orders,
    measure,
    qualifying_orders,
    quote_checks,
    ruling_diagnostics,
    summarize,
)
from .hours_18_20 import PREFIX


STOP = 23
FINAL_PREFIX = "dfc2d07e63bd95d24a6b9f2104f5db0b5ec1d9de736a8f174d16e498c91d7a13"


def primary(hours, field):
    rows = [r for h in hours for r in h[field + "events"]]
    missing = {cid for h in hours for cid in h[field + "missing_outcomes"]}
    core = deciding_orders(qualifying_orders(rows, missing))
    fills = [r for r in core if r["filled"]]
    matches = sorted({r["match_id"] for r in fills})
    known = [r for r in fills if r["winner"] is not None]
    result = measure(core)
    return {
        "candidate_matches": len(
            {m["match_id"] for h in hours for m in h[field + "matches"]}
        ),
        "markets_with_missing_outcomes": len(missing),
        "scenario_rows": len(rows),
        "distinct_signals": len(
            {(r["market_id"], r["t0_ms"], r["side"]) for r in rows}
        ),
        "matches_with_fills": len(matches),
        "wins": sum(r["side"] == r["winner"] for r in known),
        "losses": sum(r["side"] != r["winner"] for r in known),
        "unknown_winners": len(fills) - len(known),
        **{
            k: result[k]
            for k in (
                "fills",
                "entry_cost_usd",
                "entry_fee_usd",
                "v_hold",
                "v_exit10",
                "v_hold_known_fills",
                "v_exit10_known_fills",
            )
        },
        **quote_checks(core),
    }, set(matches)


def audit(
    *, through=STOP, through_sha=FINAL_PREFIX, previous=20, previous_sha=PREFIX[20]
):
    raw = (SOURCE / "fresh_hours.txt").read_bytes()
    if sha256(raw).hexdigest() != LIST_SHA:
        raise ValueError("Frozen order changed")
    order = raw.decode().splitlines()
    hours, receipts, seen_files = [], [], set()
    prefix = sha256()
    for position, hour in enumerate(order[:through], 1):
        raw = (DATA / "round1_fade/hours" / f"{hour}.json").read_bytes()
        doc = json.loads(raw)
        if (
            doc["status"] != "ok"
            or not doc["catalog_complete"]
            or not doc["fresh_registered"]
        ):
            raise ValueError(f"Unqualified frozen receipt {position}")
        h = sha256(raw)
        prefix.update(h.digest())
        if position == previous and prefix.hexdigest() != previous_sha:
            raise ValueError(f"Published {previous}-hour receipt differs")
        files = set(doc["provenance"]["files"])
        if position > previous:
            receipts.append(
                dict(
                    position=position,
                    hour=hour,
                    sha256=h.hexdigest(),
                    sealed_utc=doc["closed_utc"],
                    scenario_rows=[len(doc[k]) for k in ("events", "in_sample_events")],
                    repeated_files=sorted(files & seen_files),
                )
            )
        seen_files.update(files)
        hours.append(doc)
    if prefix.hexdigest() != through_sha:
        raise ValueError(f"{through}-hour receipt differs")
    summary = summarize(hours, order, frozen_scope=True)[0]
    holdout, source = ruling_diagnostics(hours, order)
    results = {}
    for label, field in (("out_of_sample", ""), ("original_sample", "in_sample_")):
        cumulative, _ = primary(hours, field)
        old, old_matches = primary(hours[:previous], field)
        added, new_matches = primary(hours[previous:], field)
        results[label] = dict(
            previous=old,
            added=added,
            cumulative=cumulative,
            new_filled_matches=sorted(new_matches - old_matches),
        )
    return dict(
        receipts=receipts,
        prefix_sha256=prefix.hexdigest(),
        primary=results,
        coverage={
            k: summary[k]
            for k in (
                "processed",
                "hours_total",
                "partial_or_missing",
                "markets",
                "calendar_days",
                "match_count",
                "bbo_matched",
                "bbo_order_moments",
                "decision",
            )
        },
        without_known_prior_reads=holdout,
        original_sample_hours_missing=source["unrecorded_hours"],
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, ensure_ascii=False))
