"""Audit RND1-02 positions 18–20 from the frozen receipt prefix, entirely offline."""

from collections import Counter
from hashlib import sha256
import json

from ..report import (
    DATA,
    LIST_SHA,
    SOURCE,
    deciding_orders,
    measure,
    qualifying_orders,
    quote_checks,
    ruling_diagnostics,
    summarize,
)
from .first_15_hours import show


PREFIX = {
    17: "daf072477f18438c0e3ebec82a95a7ce2f59fcfec4c22e79f8c09d76590d9f30",
    20: "b06758e65ab3927c3b89204e4c772ff814299c8dd88ca5a282b9b015ef5af635",
}


def main():
    raw_list = (SOURCE / "fresh_hours.txt").read_bytes()
    if sha256(raw_list).hexdigest() != LIST_SHA:
        raise ValueError("Frozen order changed")
    order = raw_list.decode().splitlines()
    hours, partitions = [], set()
    prefix = sha256()
    for position, hour in enumerate(order[:20], 1):
        raw = (DATA / "round1_fade/hours" / f"{hour}.json").read_bytes()
        doc = json.loads(raw)
        if (
            doc["hour"] != hour
            or doc["index"] != position - 1
            or doc["status"] != "ok"
            or not doc["catalog_complete"]
        ):
            raise ValueError(f"Invalid sealed receipt at {position}")
        digest = sha256(raw)
        prefix.update(digest.digest())
        if position in PREFIX and prefix.hexdigest() != PREFIX[position]:
            raise ValueError(f"Changed sealed prefix at {position}")
        sources = set(doc["provenance"]["files"])
        if position > 17:
            print(
                "Position, UTC, sealed, SHA-256, OOS/IS scenario rows, reused partitions"
            )
            print(
                position,
                hour,
                doc["closed_utc"],
                digest.hexdigest(),
                len(doc["events"]),
                len(doc["in_sample_events"]),
                sorted(partitions & sources),
            )
        hours.append(doc)
        partitions.update(sources)

    new = hours[17:]
    added = [r for doc in new for r in doc["events"]]
    source_rows = [r for doc in new for r in doc["in_sample_events"]]
    missing = {cid for doc in new for cid in doc["missing_outcomes"]}
    qualified = qualifying_orders(added, missing)
    core = deciding_orders(qualified)
    old_missing = {cid for doc in hours[:17] for cid in doc["missing_outcomes"]}
    old = deciding_orders(
        qualifying_orders([r for doc in hours[:17] for r in doc["events"]], old_missing)
    )
    old_matches = {r["match_id"] for r in old if r["filled"]}
    new_matches = {r["match_id"] for r in core if r["filled"]}
    print("New primary matches", sorted(new_matches - old_matches))
    by_delay = {
        delay: {
            (r["market_id"], r["t0_ms"], r["side"])
            for r in qualified
            if r["delay_s"] == delay
        }
        for delay in (5, 30)
    }
    print(
        "Signals common to delays, only 5s, only 30s",
        len(by_delay[5] & by_delay[30]),
        len(by_delay[5] - by_delay[30]),
        len(by_delay[30] - by_delay[5]),
    )
    for label, rows in [("18–20 OOS", added), ("18–20 original sample", source_rows)]:
        show(label, rows)

    summary = summarize(hours, order, frozen_scope=True)[0]
    for key in (
        "hours_total",
        "processed",
        "partial_or_missing",
        "markets",
        "match_count",
        "calendar_days",
        "market_days",
        "bbo_matched",
        "bbo_order_moments",
        "decision",
    ):
        print(key, summary[key])
    for label, rows in [("1–17", old), ("18–20", core), ("1–20", old + core)]:
        print("Primary", label, measure(rows), quote_checks(rows))
        print(
            "Exit book source",
            dict(Counter(r["exit_stored_token_source"] for r in rows if r["filled"])),
        )
    print("Excluding documented prior reads, followed by original market sample")
    for result in ruling_diagnostics(hours, order):
        print(result)


if __name__ == "__main__":
    main()
