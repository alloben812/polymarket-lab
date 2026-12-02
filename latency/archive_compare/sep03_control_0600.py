"""Compare sealed market and trade coverage for the same UTC hour on two dates."""

import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .aug26_all_categories_0500 import hour_coverage
from .stale_scan import REVISION

EXPECTED_INPUTS = {
    "2026-08-26T06": "436c4c4d15fd303943b8a938b0ee79cfe2c314114a893a685422cb91203a4214",
    "2026-09-03T06": "c2c34aa09fd056c1f1ae7c4285b6f1986c3cb24732132e72f1ea021638e6b3c8",
}


def report():
    with transfer_lock(DATA):
        august, september = [hour_coverage(hour) for hour in EXPECTED_INPUTS]
    for part in (august, september):
        if (
            set(part["published_categories"]) != part["categories"].keys()
            or part["input_bundle_sha256"] != EXPECTED_INPUTS[part["hour"]]
        ):
            raise ValueError(f"Unsealed or changed hour: {part['hour']}")
    common = august["categories"].keys() & september["categories"].keys()
    return dict(
        revision=REVISION,
        time_unit="archive receive minute UTC",
        august=august,
        september=september,
        common_categories=len(common),
        august_only=sorted(august["categories"].keys() - common),
        september_only=sorted(september["categories"].keys() - common),
        common_categories_with_september_trades_in_all_60_minutes=sorted(
            category
            for category in common
            if september["categories"][category]["trade_minutes"] == 60
        ),
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
