"""Reconstruct the direct 1 °C or below Ankara NO book around the December 2 METAR."""

import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import read_feed
from .ankara_1c_check import ROOT, digest, inspect
from .beijing_8c_check import utc
from .beijing_dec02_9c import minute

SLUG = "highest-temperature-in-ankara-on-december-2-2026-1corbelow"
PREVIOUS, CURRENT = "1796209737782", "1796210367754"
REDUCTIONS = {
    PREVIOUS: "3228716feabe0ca8eabd96ffb91b32a5ff84b68b49b4e7eef5c9a917b55dfdf8",
    CURRENT: "43f8486640cf40baa840cee8b48b02edd7d6e50a1bfa3675bb613c5331090a19",
}


def report():
    for chunk, expected in REDUCTIONS.items():
        if digest(ROOT / "reduced" / f"{chunk}.json") != expected:
            raise ValueError(f"Changed reduction at {chunk}")
    key = "LTAC/2026-12-02/1/or below"
    (fact,) = [
        row["f"]
        for row in read_feed(ROOT / CURRENT / "metar.jsonl.gz")
        if row["t"] == "fact" and row["f"]["key"] == key
    ]
    reduced = json.loads((ROOT / "reduced" / f"{CURRENT}.json").read_bytes())
    (saved,) = [row for row in reduced["facts"] if row["key"] == key]
    if any(saved.get(k) != v for k, v in fact.items()):
        raise ValueError("Raw and reduced LTAC facts differ")
    nominal, received = fact["source_ms"], fact["received_ms"]
    marks = {
        "nominal": nominal,
        "previous_station_read": fact["previous_ms"],
        "receipt": received,
        "receipt_plus_60s": received + 60000,
    }
    views = {}
    with transfer_lock(DATA):
        for chunk in REDUCTIONS:
            market, view = inspect(
                chunk, marks if chunk == CURRENT else {}, SLUG, include_quotes=True
            )
            if not (
                market["condition_id"] == fact["condition_id"]
                and market["tokens"]["No"] == fact["token"]
                and fact["outcome"] == "No"
                and market["source"] == fact["source"]
                and market["station"] == "LTAC"
                and (market["op"], market["threshold"]) == ("or below", 1)
            ):
                raise ValueError("LTAC fact does not match the direct market")
            if view["file_order_reversals"] or any(
                kind == "gap" for kind, _ in view["connection_markers"]
            ):
                raise ValueError(f"Gap or reversed frames in {chunk}")
            views[chunk] = view
    prior, current = views[PREVIOUS], views[CURRENT]
    first = current["first_frame"]
    if (
        not prior["last_frame"]
        < nominal - 60000
        < first
        <= min(marks.values())
        < nominal + 60000
        < received - 60000
        < received + 60000
        <= current["last_frame"]
    ):
        raise ValueError("Unexpected frame coverage around the source or receipt")
    quotes = [r for r in current["bbo_changes"]["No"] if r[2] is not None]
    last_offer = max(
        t for t, _, levels in quotes if t <= received and levels[1] is not None
    )
    first_empty = next(
        t for t, _, levels in quotes if last_offer < t <= received and levels[1] is None
    )
    direct_prints = [r for r in current["prints"] if r[1] == "No"]
    first_trades = {}
    for name, anchor in (("nominal", nominal), ("receipt", received)):
        r = next(row for row in direct_prints if row[0] > anchor)
        first_trades[name] = dict(
            time=utc(r[0]),
            lag_ms=r[0] - anchor,
            until_receipt_ms=received - r[0],
            side=r[2],
            price=r[3],
            size=r[4],
        )
    return dict(
        slug=SLUG,
        condition_id=fact["condition_id"],
        no_token=fact["token"],
        prior_high=fact["prior_daily_high"],
        reported_high=fact["source_value"],
        source=utc(nominal),
        receipt=utc(received),
        source_to_receipt_ms=received - nominal,
        poll_interval_ms=saved["poll_interval_ms"],
        protocol_first_reaction=saved["first_reaction"],
        missing_inputs=saved["missing_inputs"],
        paper=saved["paper"],
        anchors={
            k: {"time": row["time"], "direct_no": row["sides"]["No"]}
            for k, row in current["observed"].items()
        },
        first_recorded_no_trades=first_trades,
        direct_no_trade_count_between_nominal_and_receipt=sum(
            nominal < row[0] <= received for row in direct_prints
        ),
        empty_ask_after_last_offer_before_receipt=utc(first_empty),
        unobserved_before_nominal_window_ms=first - (nominal - 60000),
        windows=dict(
            before_nominal_from_first_frame=minute(current, first - 1, nominal),
            after_nominal=minute(current, nominal, nominal + 60000),
            before_receipt=minute(current, received - 60000, received),
            after_receipt=minute(current, received, received + 60000),
        ),
        inputs={
            k: {
                "frame_bounds_utc": [utc(v["first_frame"]), utc(v["last_frame"])],
                "files": v["sha256"],
                "reduction_sha256": REDUCTIONS[k],
            }
            for k, v in views.items()
        },
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, default=str))
