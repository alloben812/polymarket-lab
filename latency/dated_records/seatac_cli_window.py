"""Separate the published schedule from the first locally observable airport CLI signal."""

import argparse
import json
from decimal import Decimal, localcontext

from .precipitation_window import millis
from .seattle_cli_window import generate

PRODUCT = "202612010221-KSEW-CDUS46-CLISEA"
MARKET = "6422694"
END = "2026-12-01T02:50:00Z"
NS = 10**9
FEE_RATE = Decimal("0.01")


def five_seconds(changes, stamp):
    """Intersect levels, retaining their minimum displayed sizes in [t-5s,t]."""
    start = stamp - 5 * NS
    earlier = [row for row in changes if row["as_of_recv_ns"] <= start]
    if not earlier:
        return None
    rows = [earlier[-1], *(r for r in changes if start < r["as_of_recv_ns"] <= stamp)]
    if any(row["eligible_mirrored_no_asks"] is None for row in rows):
        return None
    books = [
        dict((Decimal(p), Decimal(q)) for p, q in r["eligible_mirrored_no_asks"])
        for r in rows
    ]
    return {
        p: min(b.get(p, Decimal(0)) for b in books)
        for p in books[0]
        if all(p in b for b in books)
    }


def price_levels(levels):
    return [[str(k), str(levels[k])] for k in sorted(levels)]


def budget(levels, cash=Decimal("50")):
    """A single cash-capped illustration, with the frozen per-share fee included."""
    remaining = cash
    parts = []
    qty = gross = fees = Decimal(0)
    with localcontext() as ctx:
        ctx.prec = 38
        for price, size in sorted(levels.items()):
            if remaining <= 0:
                break
            fee = FEE_RATE * price * (1 - price)
            take = min(size, remaining / (price + fee))
            qty += take
            gross += take * price
            fees += take * fee
            remaining -= take * (price + fee)
            parts.append([str(price), str(round(take, 6))])
    return dict(
        legs=parts,
        shares=str(round(qty, 6)),
        spend_before_fee_usd=str(round(gross, 6)),
        fee_usd=str(round(fees, 6)),
        total_usd=str(round(gross + fees, 6)),
        net_if_no_wins_usd=str(round(qty - gross - fees, 6)),
        net_if_no_loses_usd=str(round(-gross - fees, 6)),
    )


def ticks(changes, start, end):
    """One fresh level per crossing, until an observed removal; unknown data never clear memory."""
    used = set()
    prior = start
    detail = []
    for t in range(start, end, 60 * NS):
        for row in changes:
            if (
                prior < row["as_of_recv_ns"] <= t
                and row["eligible_mirrored_no_asks"] is not None
            ):
                used.intersection_update(
                    Decimal(p) for p, _ in row["eligible_mirrored_no_asks"]
                )
        levels = five_seconds(changes, t)
        take = (
            None
            if levels is None
            else {p: q for p, q in levels.items() if p not in used}
        )
        if take is not None:
            used.update(take)
        detail.append(
            dict(
                grid_ns=t,
                continuous_shares=None
                if levels is None
                else str(sum(levels.values(), Decimal(0))),
                fresh_levels=None if take is None else price_levels(take),
            )
        )
        prior = t
    return detail


def measure(end=END):
    doc = generate(PRODUCT, MARKET, end, end)
    marks = doc["marks_ns"]
    levels = doc["newly_crossed_seatac_no_tape"]["mirrored_eligible_changes"]
    cutoff = millis(end) * 10**6
    if cutoff <= marks["first_causal_grid"]:
        raise ValueError("missing the first causal grid tick")
    if any(doc["market_settlement"]["closed_markets"].values()):
        raise ValueError(
            "a market closed; establish the individual close time before extending"
        )
    evidence = {}
    for name, stamp in marks.items():
        if name == "issuance":
            continue
        stable = five_seconds(levels, stamp)
        evidence[name] = (
            None
            if stable is None
            else dict(
                levels=price_levels(stable),
                shares=str(sum(stable.values(), Decimal(0))),
                cost_usd=str(sum((p * q for p, q in stable.items()), Decimal(0))),
                single_50_usd_including_fee=budget(stable),
            )
        )
    formal = ticks(levels, marks["protocol"], cutoff)
    causal = ticks(levels, marks["first_causal_grid"], cutoff)
    # The tracked fixed budget is illustrated once independently for each clock.
    return dict(
        product=doc["product"],
        latest_gamma=doc["market_settlement"],
        marks_ns=marks,
        scope_market=doc["ws"][MARKET],
        direct_no_rest=doc["live_no_rest"]["no_books"][MARKET],
        direct_rest_minute_sha256=doc["live_no_rest"]["minutes_sha256"],
        ws_segments=doc["newly_crossed_seatac_no_tape"]["segments"],
        direct_no_events=doc["newly_crossed_seatac_no_tape"]["direct_no_events"],
        **(
            {"ws_depth_gaps": doc["newly_crossed_seatac_no_tape"]["depth_gaps"]}
            if "depth_gaps" in doc["newly_crossed_seatac_no_tape"]
            else {}
        ),
        data_cutoff_utc_exclusive=end,
        continuous_5s_by_mark=evidence,
        scheduled_ticks=formal,
        causal_ticks=causal,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--through",
        default=END,
        help="exclusive end covered by sealed local files (UTC)",
    )
    args = p.parse_args()
    print(json.dumps(measure(args.through), ensure_ascii=False, indent=2))
