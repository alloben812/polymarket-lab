"""Check the direct NO book around the Dec 2 Beijing METAR observation and receipt."""

from collections import Counter
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import read_feed
from .ankara_1c_check import ROOT, digest, inspect
from .beijing_8c_check import utc

SLUG = "highest-temperature-in-beijing-on-december-2-2026-9c"
NOMINAL = "1796190891317"
RECEIPT = "1796191517203"
REDUCTIONS = {
    NOMINAL: "6a83c220c582bb3f4fb813b2272a9df09754de05920137417eadf45ea3ff39b2",
    RECEIPT: "d967892dd6f25da6ed0bcd076a24500dc307feccd757390772c21c9c6794cc17",
}


def minute(view, start, end):
    prints = [r for r in view["prints"] if start < r[0] <= end]
    direct = [
        [utc(t), side, price, size]
        for t, token, side, price, size in prints
        if token == "No"
    ]
    quotes = [r for r in view["bbo_changes"]["No"] if start < r[0] <= end]
    withdrawals = [utc(t) for t, _, top in quotes if top is not None and top[1] is None]
    return dict(
        print_counts_by_outcome=Counter(p[1] for p in prints),
        direct_no_prints=direct,
        direct_no_bbo_changes=len(quotes),
        first_observed_bbo_without_no_ask=next(iter(withdrawals), None),
    )


def report():
    for chunk, expected in REDUCTIONS.items():
        if digest(ROOT / "reduced" / f"{chunk}.json") != expected:
            raise ValueError(f"Changed sealed reduction at {chunk}")
    saved = json.loads((ROOT / "reduced" / f"{RECEIPT}.json").read_bytes())
    (fact,) = [
        r["f"] for r in read_feed(ROOT / RECEIPT / "metar.jsonl.gz") if r["t"] == "fact"
    ]
    (result,) = saved["facts"]
    if any(result.get(k) != v for k, v in fact.items()):
        raise ValueError("The reduced fact differs from the METAR feed")
    views = {}
    with transfer_lock(DATA):
        for chunk, label in ((NOMINAL, "source_ms"), (RECEIPT, "received_ms")):
            at = fact[label]
            marks = {
                name: at + offset
                for name, offset in (
                    ("minus_60s", -60000),
                    ("anchor", 0),
                    ("plus_60s", 60000),
                )
            }
            market, view = inspect(chunk, marks, SLUG, include_quotes=True)
            if not (
                market["condition_id"] == fact["condition_id"]
                and market["tokens"]["No"] == fact["token"]
                and fact["outcome"] == "No"
                and market["source"] == fact["source"]
                and market["station"] == "ZBAA"
                and market["op"] == "exact"
                and market["threshold"] == 9
            ):
                raise ValueError("Source fact is not bound to the exact 9 C market")
            if (
                view["file_order_reversals"]
                or not view["first_frame"]
                <= marks["minus_60s"]
                < marks["plus_60s"]
                <= view["last_frame"]
                or any(
                    marks["minus_60s"] <= t <= marks["plus_60s"]
                    for _, t in view["connection_markers"]
                )
            ):
                raise ValueError("Discontinuous archive inside the comparison window")
            views[label] = dict(
                source_hashes=view["sha256"],
                frame_bounds_utc=[utc(view["first_frame"]), utc(view["last_frame"])],
                book_by_anchor={
                    k: v["sides"]["No"] for k, v in view["observed"].items()
                },
                minute_ending_at_anchor=minute(view, marks["minus_60s"], at),
                minute_after_anchor=minute(view, at, marks["plus_60s"]),
            )
    return dict(
        slug=SLUG,
        condition_id=fact["condition_id"],
        token_no=fact["token"],
        source=fact["source"],
        station_key=fact["key"],
        prior_daily_high=fact["prior_daily_high"],
        source_value=fact["source_value"],
        source_time=utc(fact["source_ms"]),
        previous_poll=utc(fact["previous_ms"]),
        receipt=utc(fact["received_ms"]),
        poll_interval_ms=result["poll_interval_ms"],
        source_to_receipt_ms=fact["received_ms"] - fact["source_ms"],
        paper=result["paper"],
        missing_inputs=result["missing_inputs"],
        protocol_first_reaction=result["first_reaction"],
        reduction_sha256=REDUCTIONS,
        observations=views,
    )


if __name__ == "__main__":
    print(json.dumps(report(), default=str, indent=2, sort_keys=True))
