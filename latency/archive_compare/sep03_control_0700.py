"""Check sealed archive coverage by receive minute for one hour or the 07 UTC comparison."""

import argparse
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
SEALED_HOURS = {
    **INPUT_SHA256,
    "2026-08-26T10": "c189b3f95e4fb951b9ae872ee9b48e07597b0ae5f87e555f32d18d7853c6153d",
    "2026-08-26T11": "ae01a2973d6891745390c591c403a91c8d57b06fd54e6f381853963f2d9d79ad",
    "2026-08-31T11": "9fce3f2e14a0039b69d8aa5c989fc093656006a5ddbfe123881be08ebe298572",
    "2026-09-03T08": "8b5e4b587e4fd8b718ea85dbafe24e8a6c44538678360ccef46e70aac4d56f6d",
    "2026-09-03T09": "3264991b0fde99b48de59cf4b1272fddec71a839256c62f6b337f7e5196830b2",
    "2026-09-03T10": "f594e98164d816ac2f4d75aaa3799247d8d38abd98eedaaca545d6a80dde9d62",
    "2026-09-03T11": "f71a1a017ad7d535f86aa62f328d3ad3045ac14e509aff34845235a4056a8725",
}


def report(archive_hour=None):
    inputs = (
        INPUT_SHA256 if archive_hour is None
        else {archive_hour: SEALED_HOURS[archive_hour]}
    )
    hours = []
    with transfer_lock(DATA):
        for hour, digest in inputs.items():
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-hour", choices=SEALED_HOURS)
    args = parser.parse_args()
    print(json.dumps(report(args.archive_hour), indent=2, sort_keys=True))
