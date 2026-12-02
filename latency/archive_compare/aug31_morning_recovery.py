"""Verify the returning archive prints on Aug 31 using only the newly sealed hour."""

from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .aug26_all_categories_0500 import hour_coverage
from .aug26_trade_recovery import gap_quote_counts, hour_totals, recovery_counts, utc_minute


HOUR = "2026-08-31T10"
HOUR_INPUTS = "cf43c1cfa03a28df095cf28d618acc976750a1541e852701d24bdb48c2ab7adc"


def report():
    previous = Path(__file__).with_name("aug31_gap_through_1000.md").read_bytes()
    previous_digest = sha256(previous).hexdigest()
    if previous_digest != "206777653e7aeb26ab9a238dfdd3ecc5aca4ede303aadc20545c5e12ad502200":
        raise ValueError("Published 208-minute receipt changed")
    with transfer_lock(DATA):
        hour = hour_coverage(HOUR)
        if len(hour["categories"]) != 17 or hour["input_bundle_sha256"] != HOUR_INPUTS:
            raise ValueError("Incomplete or changed recovery hour")
        recovery = min(hour["minutes_with_trades"])
        first_by_category, boundaries = recovery_counts(hour, recovery)
        quotes = gap_quote_counts([(HOUR, range(recovery))], hour["published_categories"])
    if quotes["minutes_with_quotes"] != recovery or hour["quote_minutes"] != 60:
        raise ValueError("Incomplete quote coverage")
    first_absent = utc_minute("2026-08-31T06", 32)
    prior_minutes = (utc_minute(HOUR, 0) - first_absent) // timedelta(minutes=1)
    if prior_minutes != 208:
        raise ValueError("Previously verified interval does not end at this hour")
    return {
        "basis": "UTC archive receive minute (timestamp + recv_lag_ms)",
        "published_earlier_receipt_sha256": previous_digest,
        "previously_verified_minutes": prior_minutes,
        "first_absent_minute": first_absent.isoformat(),
        "first_return_minute": utc_minute(HOUR, recovery).isoformat(),
        "consecutive_minutes_without_prints": prior_minutes + recovery,
        "quotes_during_new_gap_minutes": quotes,
        "boundary_markets": boundaries,
        "first_print_minute_in_hour_by_category": first_by_category,
        "recovery_hour": hour_totals(hour),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
