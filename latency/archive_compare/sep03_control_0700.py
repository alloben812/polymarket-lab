"""Compare three fixed, fully sealed archive hours by local receive minute."""

import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .aug26_all_categories_0500 import hour_coverage
from .stale_scan import REVISION

INPUT_SHA256 = {
    "2026-08-26T07": "23bd7fda768c13e8318c93a0d6ed44507b42dd5f897463831881899cb63066a6",
    "2026-08-31T07": "a6d0c76ff0c288967a0981846a2c49d2722218b8abcff0e50f3b899d53ddfaf1",
    "2026-09-03T07": "2a7a916959d77cdc4e1d88e901ef3f8a05b8cf6c84298c96f771a179c7d1441a",
}


def report():
    hours = []
    with transfer_lock(DATA):
        for hour, digest in INPUT_SHA256.items():
            part = hour_coverage(hour)
            categories = part["categories"]
            if (
                part["input_bundle_sha256"] != digest
                or sorted(categories) != part["published_categories"]
            ):
                raise ValueError(f"Sealed inputs changed for {hour}")
            trades = part["minutes_with_trades"]
            hours.append(
                {
                    "hour_utc": hour,
                    "input_bundle_sha256": digest,
                    "rows": part["rows"],
                    "quote_minutes": part["quote_minutes"],
                    "trade_minutes": len(trades),
                    "first_trade_minute": min(trades, default=None),
                    "last_trade_minute": max(trades, default=None),
                    "distinct_markets_with_quotes": part["unique_quoted_cids"],
                    "distinct_markets_with_trades": part["unique_traded_cids"],
                    "trade_minutes_by_category": {
                        name: row["trade_minutes"] for name, row in categories.items()
                    },
                }
            )
    return {
        "revision": REVISION,
        "time_basis": "archive receive minute UTC (timestamp + recv_lag_ms)",
        "hours": hours,
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
