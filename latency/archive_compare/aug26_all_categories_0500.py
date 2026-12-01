"""Extend the published Aug 26 receive-minute gap using locally sealed category masks."""

from datetime import datetime, timedelta
from functools import reduce
from hashlib import sha256
import json
from operator import or_

from .aug26_all_categories_0403 import inspect
from .aug31_trade_gap import read_sources
from .stale_scan import OUT, REVISION


def hour_coverage(hour, *, only=None):
    manifest = json.loads((OUT / "manifests" / (hour + ".json")).read_bytes())
    published = sorted(f["category"] for f in manifest["files"])
    if len(published) != len(set(published)):
        raise ValueError(f"Repeated category in {hour}")
    selected = published if only is None else only
    categories, refs = {}, {}
    quoted, traded = set(), set()
    quote_bits = trade_bits = 0
    for category in selected:
        _, summary, mask, refs[category] = read_sources(hour, category)
        rows = mask["markets"]
        if (
            len(rows) != summary["markets"]
            or sum(r[0] for r in rows.values()) != summary["rows"]
        ):
            raise ValueError(f"Inconsistent row counts at {hour} {category}")
        quotes = reduce(or_, (r[2] for r in rows.values()), 0)
        trades = reduce(or_, (r[3] for r in rows.values()), 0)
        quote_bits |= quotes
        trade_bits |= trades
        quoted.update(cid for cid, r in rows.items() if r[2])
        traded.update(cid for cid, r in rows.items() if r[3])
        categories[category] = dict(
            rows=summary["rows"],
            quote_minutes=quotes.bit_count(),
            trade_minutes=trades.bit_count(),
        )
    return dict(
        hour=hour,
        categories=categories,
        published_categories=published,
        rows=sum(x["rows"] for x in categories.values()),
        unique_quoted_cids=len(quoted),
        unique_traded_cids=len(traded),
        quote_minutes=quote_bits.bit_count(),
        minutes_with_trades=[m for m in range(60) if trade_bits & (1 << m)],
        input_bundle_sha256=sha256(
            json.dumps(refs, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )


def report():
    before = inspect("2026-08-26T04")
    full = hour_coverage("2026-08-26T05")
    # Freeze the next hour's available evidence; new seals belong in a later receipt.
    neighbor = hour_coverage("2026-08-26T06", only=["crypto"])
    categories = sorted(before["category_counts"])
    if (
        categories != full["published_categories"]
        or categories != neighbor["published_categories"]
    ):
        raise ValueError("Category rosters differ at the hour boundary")
    previous_last = max(before["minutes_with_trades"])
    if full["minutes_with_trades"]:
        raise ValueError("A print was observed in the extension hour")
    previous_quotes = set(before["minutes_with_quotes"])
    if (
        not previous_quotes.issuperset(range(previous_last + 1, 60))
        or full["quote_minutes"] != 60
    ):
        raise ValueError("Missing quote minutes inside the reported gap")
    before_hour = datetime.fromisoformat(before["hour"])
    start = before_hour + timedelta(minutes=previous_last + 1)
    extension = datetime.fromisoformat(full["hour"])
    end_exclusive = extension + timedelta(hours=1)
    if extension != before_hour + timedelta(
        hours=1
    ) or end_exclusive != datetime.fromisoformat(neighbor["hour"]):
        raise ValueError("Expected three adjacent archive hours")
    return dict(
        revision=REVISION,
        time_unit="archive receive minute UTC",
        previous_hour_inputs_sha256=before["input_bundle_sha256"],
        last_observed_trade_minute=(start - timedelta(minutes=1)).strftime("%H:%M"),
        gap_start=start.strftime("%H:%M"),
        verified_through_exclusive=end_exclusive.strftime("%H:%M"),
        minimum_minutes=(end_exclusive - start) // timedelta(minutes=1),
        full_hour=full,
        next_hour_pinned_subset=neighbor,
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
