"""Summarize the eight turnover-selected, family-tagged LoL hours from sealed scores."""

from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from math import fsum

from .lol_first_replay import OUT, SEALED, readonly, sealed_rows
from .part_b_metrics import LIVE_DELAYS, lower_key, period_report
from .part_b_net import DATA, transfer_lock

RANKING_SHA = "28f0979ece478a5ce18a79c1863f7290ab822f4610ea4e6d9f43039628c30666"


def marked_bounds(signals, delay, budget):
    books = [signal["fill"][str(delay)] for signal in signals]
    fills = [book[str(budget)] for book in books if book is not None]
    bought = [fill for fill in fills if fill["shares"] > 0]
    missing = [fill for fill in bought if fill["pnl"] is None]
    known = fsum(fill["pnl"] for fill in fills if fill["pnl"] is not None)
    lower = known - fsum(fill["cost"] + fill["fee"] for fill in missing)
    upper = lower + fsum(fill["shares"] for fill in missing)
    return dict(
        depth_missing=len(books) - len(fills),
        bought=len(bought),
        zero_without_purchase=len(fills) - len(bought),
        unmarked_buys=len(missing),
        settled_buys=sum(fill["settlement_pnl"] is not None for fill in bought),
        spent=fsum(fill["cost"] for fill in bought),
        fees=fsum(fill["fee"] for fill in bought),
        shares=fsum(fill["shares"] for fill in bought),
        known_marked_usd=known,
        # Missing depth means the size and cash spent are themselves unknown.
        all_signal_bounds_usd=[lower, upper] if len(fills) == len(books) else None,
    )


def report():
    with transfer_lock(DATA), closing(readonly(OUT / "coverage.sqlite")) as db:
        family = json.loads((OUT / "selection.json").read_bytes())["families"]["lol"]
        ranking = json.dumps(family, sort_keys=True, separators=(",", ":")).encode()
        if sha256(ranking).hexdigest() != RANKING_SHA:
            raise ValueError("Family-tag selection changed")
        selected = family["top"]
        hours = {item["hour"]: sealed_rows(db, item["hour"]) for item in selected}

    market_hours = [r for records in hours.values() for r in records]
    measured = [r for r in market_hours if not r.get("missing")]
    signals = [s for r in measured for s in r["triggers"]]
    unique = {
        (r["cid"], s["t"], s["direction"]) for r in measured for s in r["triggers"]
    }
    if len(unique) != len(signals):
        raise ValueError("Repeated signal across market-hour receipts")
    period = period_report(measured, {r["start_ms"] for r in measured}, seed=7)
    per_delay = {
        str(delay): {str(b): marked_bounds(signals, delay, b) for b in (20, 50)}
        for delay in LIVE_DELAYS
    }
    retrospective = {}
    for method in ("primary", "exploratory_60s"):
        model = period[method]
        retrospective[method] = dict(
            statuses=model["statuses"],
            confirmed_clusters=model["confirmed_clusters"],
            standing_usd_t0=model["standing"]["0"]["profit"],
            standing_measured_t0=model["standing"]["0"]["measured"],
            standing_missing_t0=model["standing"]["0"]["missing"],
            share_gone=model["share_gone"],
            upper_at_delays={
                str(delay): {
                    str(b): {
                        key: model["upper"][str(delay)][str(b)][key]
                        for key in ("profit", "measured", "missing")
                    }
                    for b in (20, 50)
                }
                for delay in LIVE_DELAYS
            },
        )

    jumps = [e for r in measured for e in r["repricings"]]
    last_hour = hours[selected[-1]["hour"]]
    last_hour_signals = [s for r in last_hour for s in r.get("triggers", [])]
    return dict(
        scope=family["scope"],
        ranked_hours=family["hours_read"],
        selection_sha256=RANKING_SHA,
        hours_by_tagged_turnover=[
            {
                **item,
                "score_sha256": SEALED[item["hour"]][1],
                "market_hours": len(hours[item["hour"]]),
            }
            for item in selected
        ],
        whole_hours=sum(
            all(
                not r.get("missing") and r["history_available_by_first_quiet_window"]
                for r in rows
            )
            for rows in hours.values()
        ),
        market_hours=len(market_hours),
        distinct_markets=len({r["cid"] for r in market_hours}),
        measured_market_hours=len(measured),
        distinct_measured_markets=len({r["cid"] for r in measured}),
        proven_opening_market_hours=sum(r["opening_proven"] for r in measured),
        history_available_by_first_quiet_window=sum(
            r["history_available_by_first_quiet_window"] for r in measured
        ),
        missing_reasons=Counter(r["missing"] for r in market_hours if r.get("missing")),
        prints_in_scored_market_hours=sum(r["trades"] for r in measured),
        prints_in_ranking=sum(item["trades"] for item in selected),
        turnover_usd=str(sum(Decimal(item["turnover_usd"]) for item in selected)),
        repricings=len(jumps),
        repricing_clusters=period["repricing_clusters"],
        bbo_both_match=period["checks_both_match"],
        bbo_checks=[
            dict(
                matched=sum(e["checks"][i] is True for e in jumps),
                mismatch=sum(e["checks"][i] is False for e in jumps),
                unknown=sum(e["checks"][i] is None for e in jumps),
            )
            for i in (0, 1)
        ],
        retrospective=retrospective,
        signals=len(signals),
        signal_clusters=period["trigger_clusters"],
        distinct_signal_markets=len({r["cid"] for r in measured if r["triggers"]}),
        signals_per_match=Counter(
            lower_key(r) for r in measured for _ in r["triggers"]
        ),
        signals_in_last_ranked_hour_at_2s={
            str(b): marked_bounds(last_hour_signals, 2000, b) for b in (20, 50)
        },
        at_delays_ms=per_delay,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            report(), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False
        )
    )
