"""Check independent BTC receipts and public trade tapes around two fixed outages."""

from contextlib import closing
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3

from latency.run import DATA
from .feed_gap_1152 import fingerprint, measure


SPORT = Path(__file__).resolve().parents[1] / "postgame/gap-1405-20261201.json"


def receipt_range(stamps, lo, hi, ns_per_unit):
    inside = [t for t in stamps if lo < t * ns_per_unit < hi]
    return dict(
        rows=len(inside),
        distinct_stamps=len(set(inside)),
        first=inside[0] if inside else None,
        last=inside[-1] if inside else None,
        max_internal_pause=max(
            (b - a for a, b in zip(inside, inside[1:])), default=None
        ),
    )


def audit(start, stop, interval):
    lo, hi = interval
    series = measure(start, stop, include_observations=True)
    obs = series.pop("observations")
    all_trades = obs["trades"]
    for pause in series["forward_binance_inside_market_pauses"]:
        ticks = pause.pop("binance_trades")
        pause["received_trades"] = len(ticks)
        pause["first_last"] = [ticks[0], ticks[-1]] if ticks else []
    inside_trades = [v for v in all_trades if lo < v[0] * 10**6 < hi]
    inside_seconds = [r for r in obs["seconds"] if lo < r[1] * 10**6 < hi]
    # Include only provider seconds contained in the interval even with their full second of uncertainty.
    first_second = (lo + 10**9 - 1) // 10**9
    end_second = hi // 10**9
    prints = [r for r in obs["public_prints"] if first_second <= r[0] < end_second]
    keys = {r[0] for r in obs["seconds"]}
    series["focus"] = dict(
        interval_ns=interval,
        legacy_market_receipt_ns=receipt_range(obs["legacy"], lo, hi, 1),
        forward_market_receipt_ms=receipt_range(obs["market"], lo, hi, 10**6),
        binance_local_ms=receipt_range([v[0] for v in all_trades], lo, hi, 10**6),
        binance_first_last_receipt_exchange_ms_and_id=[
            inside_trades[0],
            inside_trades[-1],
        ]
        if inside_trades
        else [],
        closed_seconds_by_decision_clock=len(inside_seconds),
        carried_closes_by_decision_clock=sum(r[2] for r in inside_seconds),
        fully_contained_second_keys=end_second - first_second,
        missing_fully_contained_second_keys=sorted(
            set(range(first_second, end_second)) - keys
        ),
        c12_rewarded_rows_in_full_provider_seconds=len(prints),
        c12_rewarded_distinct_cids_in_full_provider_seconds=len({r[1] for r in prints}),
    )
    series["binance_full_window"] = dict(
        rows=len(all_trades),
        distinct_ids=len({r[2] for r in all_trades}),
        first=all_trades[0],
        last=all_trades[-1],
    )
    series["second_keys_in_receipt_files"] = [min(keys), max(keys), len(keys)]
    dbpath = DATA / "forward-paper/decisions.sqlite"
    with closing(sqlite3.connect(dbpath.as_uri() + "?mode=ro", uri=True)) as db:
        (series["paper_ledger_rows_in_receipt_window"],) = db.execute(
            "SELECT count(*) FROM paper_records WHERE td>=? AND td<?",
            (start * 60000, stop * 60000),
        ).fetchone()
    return series


def event_ns(value):
    whole, fraction = value.removesuffix("Z").split(".")
    return int(
        datetime.fromisoformat(whole).replace(tzinfo=UTC).timestamp()
    ) * 10**9 + int(fraction.ljust(9, "0"))


def main():
    sport_sha = fingerprint(SPORT)
    if sport_sha != "48227cf3e7c4a74e8b48b56fcb0a24d7afc7630b188d96e42428bc69a8387222":
        raise ValueError("Published sport window changed")
    sport = json.loads(SPORT.read_bytes())
    (window,) = sport["windows"]
    sport_bounds = [
        event_ns(window[k]["received"]) for k in ("last_wire", "first_data")
    ]
    earlier = audit(29935556, 29935559, [1796133419031 * 10**6, 1796133434575 * 10**6])
    (gap,) = [
        r
        for r in earlier["forward_markers"]
        if r["type"] == "gap" and r["feed"] == "market"
    ]
    if [gap[k] * 10**6 for k in ("start_ms", "end_ms")] != earlier["focus"][
        "interval_ns"
    ]:
        raise ValueError("Market socket markers differ from selected interval")
    print(
        json.dumps(
            dict(
                sports_receipt_sha256=sport_sha,
                earlier_market_gap=earlier,
                during_postgame=audit(29935563, 29935568, sport_bounds),
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
