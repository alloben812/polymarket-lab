"""Bracket the first archive trade after the Aug 26 gap using sealed minute masks."""

from datetime import UTC, datetime, timedelta
import json

from .aug26_all_categories_0403 import inspect
from .aug26_all_categories_0500 import hour_coverage
from .stale_scan import REVISION


def report():
    first = inspect("2026-08-26T04")
    full = [hour_coverage("2026-08-26T05"), hour_coverage("2026-08-26T06")]
    # Pin the following hour to the category sealed at this observation.
    following = hour_coverage("2026-08-26T07", only=["crypto"])
    control = hour_coverage("2026-09-03T05")
    roster = sorted(first["category_counts"])
    if any(h["published_categories"] != roster for h in [*full, following]):
        raise ValueError("August category rosters differ")
    last_print = max(first["minutes_with_trades"])
    if not set(range(last_print + 1, 60)).issubset(first["minutes_with_quotes"]):
        raise ValueError("Missing quotes in the first hour of the gap")
    if any(h["minutes_with_trades"] or h["quote_minutes"] != 60 for h in full):
        raise ValueError(
            "An extension hour contains a trade or a minute without quotes"
        )
    previous_print = datetime.fromisoformat(first["hour"]).replace(
        tzinfo=UTC, minute=last_print
    )
    start = previous_print + timedelta(minutes=1)
    lower = datetime.fromisoformat(following["hour"]).replace(tzinfo=UTC)
    upper = lower + timedelta(minutes=min(following["minutes_with_trades"]))
    return dict(
        revision=REVISION,
        time_unit="archive receive minute UTC",
        previous_print=previous_print.isoformat(),
        verified_start=start.isoformat(),
        verified_through_exclusive=lower.isoformat(),
        first_subsequent_print_minute_bounds_inclusive=[
            lower.isoformat(),
            upper.isoformat(),
        ],
        minimum_minutes=(lower - start) // timedelta(minutes=1),
        maximum_minutes=(upper - start) // timedelta(minutes=1),
        first_hour_inputs_sha256=first["input_bundle_sha256"],
        full_hours=full,
        next_hour_pinned_subset=following,
        september_control=control,
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
