"""Extend the Aug 31 morning gap through sealed all-category archive hours."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .aug26_all_categories_0500 import hour_coverage
from .aug26_trade_recovery import gap_quote_counts, hour_totals, utc_minute
from .aug31_gap_0632 import HOUR, INPUT_SHA256
from .stale_scan import REVISION


def report(through_hour):
    crypto = Path(__file__).with_name("aug31_trade_gap.json").read_bytes()
    if (
        sha256(crypto).hexdigest()
        != "68b8ce3ff9217a79fc27e59e6b26b9618d7ac94aace459dbabd07100b5aa05ec"
    ):
        raise ValueError("Pinned crypto recovery changed")
    crypto = json.loads(crypto)
    start_hour = int(HOUR[-2:])
    recovery_hour, recovery_minute = map(int, crypto["first_after"].split(":"))
    if not start_hour <= through_hour <= recovery_hour:
        raise ValueError(
            "Choose an hour between the known opening and crypto recovery hours"
        )
    hours = []
    windows = []
    recovery = None
    with transfer_lock(DATA):
        for h in range(start_hour, through_hour + 1):
            key = f"{crypto['date_utc']}T{h:02d}"
            part = hour_coverage(key)
            roster = part["published_categories"]
            if h == start_hour:
                if part["input_bundle_sha256"] != INPUT_SHA256:
                    raise ValueError("Published gap opening changed")
                first = max(part["minutes_with_trades"]) + 1
                start = utc_minute(key, first)
                categories = roster
                minute_range = range(first, 60)
            else:
                if roster != categories:
                    raise ValueError(f"Category roster changed at {key}")
                end_minute = min(part["minutes_with_trades"], default=60)
                minute_range = range(end_minute)
                if end_minute < 60:
                    recovery = utc_minute(key, end_minute)
            hours.append(hour_totals(part))
            windows.append((key, minute_range))
            if recovery is not None:
                break
        quotes = gap_quote_counts(windows, categories)
    end = utc_minute(key, minute_range.stop)
    crypto_end = utc_minute(
        f"{crypto['date_utc']}T{recovery_hour:02d}", recovery_minute
    )
    verified = int((end - start).total_seconds() // 60)
    if end > crypto_end or verified != quotes["minutes_with_quotes"]:
        raise ValueError("Inconsistent recovery bound or missing quote minutes")
    return dict(
        revision=REVISION,
        basis="archive receive minute UTC (timestamp + recv_lag_ms)",
        first_absent=start.isoformat(),
        verified_to_exclusive=end.isoformat(),
        first_observed_recovery=recovery.isoformat() if recovery else None,
        latest_possible_recovery=(recovery or crypto_end).isoformat(),
        verified_minutes=verified,
        quotes_in_gap=quotes,
        hours=hours,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--through-hour",
        type=int,
        required=True,
        help="last UTC hour to check, inclusive",
    )
    args = parser.parse_args()
    print(json.dumps(report(args.through_hour), indent=2, sort_keys=True))
