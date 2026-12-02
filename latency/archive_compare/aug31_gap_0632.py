"""Check the start of the Aug 31 morning archive gap across all published categories."""

from hashlib import sha256
import json
from pathlib import Path

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .aug26_all_categories_0500 import hour_coverage
from .aug26_trade_recovery import gap_quote_counts, hour_totals, utc_minute
from .aug31_trade_gap import read_sources
from .sep03_control_0600 import EXPECTED_INPUTS
from .stale_scan import REVISION

HOUR = "2026-08-31T06"
INPUT_SHA256 = "216eb6276e40ea72595b8dfafa141725bfe115d0d73e43869cc2f3b16af19189"


def boundary_markets(categories, minutes):
    quotes = {m: set() for m in minutes}
    prints = {m: set() for m in minutes}
    print_categories = {m: set() for m in minutes}
    for category in categories:
        _, _, mask, _ = read_sources(HOUR, category)
        for cid, (_, _, quote_bits, trade_bits) in mask["markets"].items():
            for minute in minutes:
                if quote_bits & (1 << minute):
                    quotes[minute].add(cid)
                if trade_bits & (1 << minute):
                    prints[minute].add(cid)
                    print_categories[minute].add(category)
    return {
        utc_minute(HOUR, m).isoformat(): dict(
            quoted_markets=len(quotes[m]),
            traded_markets=len(prints[m]),
            categories_with_trades=sorted(print_categories[m]),
        )
        for m in minutes
    }


def report():
    with transfer_lock(DATA):
        hour = hour_coverage(HOUR)
        control = hour_coverage("2026-09-03T06")
        if (
            hour["input_bundle_sha256"] != INPUT_SHA256
            or control["input_bundle_sha256"] != EXPECTED_INPUTS[control["hour"]]
        ):
            raise ValueError("Source fingerprints changed")
        categories = sorted(hour["categories"])
        if len(categories) != 17 or categories != hour["published_categories"]:
            raise ValueError("Incomplete Aug 31 category roster")
        previous = max(hour["minutes_with_trades"])
        tail = range(previous + 1, 60)
        if not tail or hour["minutes_with_trades"] != list(range(previous + 1)):
            raise ValueError("Expected a continuous printed interval before the gap")
        edges = boundary_markets(categories, [previous, tail.start, tail.stop - 1])
        quotes = gap_quote_counts([(HOUR, tail)], categories)
    if quotes["minutes_with_quotes"] != len(tail):
        raise ValueError("A gap minute has no quote in the union of markets")
    from_utc = utc_minute(HOUR, tail.start).isoformat()
    to_utc = utc_minute(HOUR, 60).isoformat()
    c8 = json.loads(Path(__file__).with_name("aug31_public_tapes.json").read_bytes())
    c8_sha = sha256(
        json.dumps(c8, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    gap = c8["gap"]
    if (
        c8_sha != "1564e4ec3e87c99c6b5c9ae4c246a351d81f11a68ef603503cb3a2ce24a26067"
        or not gap["utc_half_open"][0] <= from_utc < to_utc <= gap["utc_half_open"][1]
        or gap["public_trade_rows"] != 0
    ):
        raise ValueError(
            "Published C8 zero-row interval does not cover this subinterval"
        )
    return dict(
        revision=REVISION,
        time_basis="archive receive minute UTC (timestamp + recv_lag_ms)",
        first_absent=from_utc,
        verified_to_exclusive=to_utc,
        minimum_gap_minutes=len(tail),
        boundary=edges,
        quotes_inside_verified_gap=quotes,
        hour=hour_totals(hour),
        c8_previously_checked_crypto_subset=dict(
            receipt_sha256=c8_sha,
            wider_interval=gap["utc_half_open"],
            markets=gap["matched_c8_markets"],
            pages=gap["tape_checks"]["verified_pages"],
            trade_rows_in_wider_interval=gap["public_trade_rows"],
        ),
        control=hour_totals(control),
        control_trade_minutes_in_same_interval=len(
            set(tail) & set(control["minutes_with_trades"])
        ),
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
