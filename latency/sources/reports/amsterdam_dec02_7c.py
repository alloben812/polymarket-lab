"""Replay the December 2 Amsterdam 7 °C market around the METAR observation and receipt."""

import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import read_feed
from .ankara_1c_check import ROOT, digest, inspect
from .beijing_8c_check import utc
from .beijing_dec02_9c import minute

SLUG = "highest-temperature-in-amsterdam-on-december-2-2026-7c"
PREVIOUS, CURRENT = "1796202823748", "1796203450733"
REDUCTIONS = {
    PREVIOUS: "aca584912170f40bc144a798d5d0952da6b02103c1d53b8909f46b22a0b5cdad",
    CURRENT: "39b9f499294df4b60d54172efdaf81fd839b5b6d94290c014f919a07147b500f",
}


def report():
    for chunk, expected in REDUCTIONS.items():
        if digest(ROOT / "reduced" / f"{chunk}.json") != expected:
            raise ValueError(f"Changed reduction at {chunk}")
    (saved,) = json.loads((ROOT / "reduced" / f"{CURRENT}.json").read_bytes())["facts"]
    (fact,) = [
        r["f"] for r in read_feed(ROOT / CURRENT / "metar.jsonl.gz") if r["t"] == "fact"
    ]
    if any(saved.get(k) != v for k, v in fact.items()):
        raise ValueError("Reduced and raw source facts differ")
    anchors = {key: fact[key] for key in ("source_ms", "received_ms")}
    marks = {
        f"{key}_{name}": at + offset
        for key, at in anchors.items()
        for name, offset in (("minus60", -60000), ("at", 0), ("plus60", 60000))
    }
    marks["previous_station_read"] = fact["previous_ms"]
    views = {}
    with transfer_lock(DATA):
        for chunk in (PREVIOUS, CURRENT):
            market, view = inspect(
                chunk, marks if chunk == CURRENT else {}, SLUG, include_quotes=True
            )
            if not (
                market["condition_id"] == fact["condition_id"]
                and market["tokens"]["No"] == fact["token"]
                and fact["outcome"] == "No"
                and market["source"] == fact["source"]
                and market["station"] == "EHAM"
                and market["op"] == "exact"
                and market["threshold"] == 7
            ):
                raise ValueError(
                    "Market, outcome or source does not match the sealed fact"
                )
            if view["file_order_reversals"] or any(
                kind == "gap" for kind, _ in view["connection_markers"]
            ):
                raise ValueError(f"Gap or reversed receipt time inside {chunk}")
            views[chunk] = view
    prior, current = views[PREVIOUS], views[CURRENT]
    if (
        not prior["last_frame"]
        < marks["source_ms_minus60"]
        < current["first_frame"]
        <= marks["source_ms_at"]
        < marks["source_ms_plus60"]
        <= current["last_frame"]
    ):
        raise ValueError("Coverage around the publication-minute boundary changed")
    if (
        not current["first_frame"]
        <= marks["received_ms_minus60"]
        < marks["received_ms_plus60"]
        <= current["last_frame"]
    ):
        raise ValueError("Incomplete receipt window")
    windows = {}
    for key, at in anchors.items():
        start = max(at - 60000, current["first_frame"] - 1)
        windows[key] = dict(
            start_before_anchor_utc=utc(max(at - 60000, current["first_frame"])),
            unobserved_prefix_ms=max(0, current["first_frame"] - (at - 60000)),
            before=minute(current, start, at),
            after=minute(current, at, at + 60000),
        )
    segments = {}
    for chunk, view in views.items():
        before = [
            row
            for row in view["bbo_changes"]["No"]
            if row[0] <= fact["received_ms"] and row[2] is not None
        ]
        offered = [row for row in before if row[2][1] is not None]
        segments[chunk] = dict(
            frame_bounds_utc=[utc(view["first_frame"]), utc(view["last_frame"])],
            input_sha256=view["sha256"],
            no_bbo_changes_before_receipt=len(before),
            no_bbo_changes_with_ask_before_receipt=len(offered),
            last_no_bbo_with_ask_before_receipt=[utc(offered[-1][0]), offered[-1][2]]
            if offered
            else None,
        )
    return dict(
        slug=SLUG,
        cid=fact["condition_id"],
        direct_no_token=fact["token"],
        source=fact["source"],
        prior_high=fact["prior_daily_high"],
        reported_high=fact["source_value"],
        source_time=utc(fact["source_ms"]),
        previous_station_read=utc(fact["previous_ms"]),
        receipt=utc(fact["received_ms"]),
        source_to_receipt_ms=fact["received_ms"] - fact["source_ms"],
        poll_interval_ms=saved["poll_interval_ms"],
        missing_inputs=saved["missing_inputs"],
        paper=saved["paper"],
        protocol_first_reaction=saved["first_reaction"],
        direct_book_at_marks={
            k: v["sides"]["No"] for k, v in current["observed"].items()
        },
        windows=windows,
        segments=segments,
        reduction_sha256=REDUCTIONS,
    )


if __name__ == "__main__":
    print(json.dumps(report(), default=str, indent=2, sort_keys=True))
