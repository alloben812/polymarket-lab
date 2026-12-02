"""Reconstruct the direct 13 °C London NO book around the 2 December METAR."""

import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import read_feed
from .ankara_1c_check import ROOT, digest, inspect
from .beijing_8c_check import utc
from .beijing_dec02_9c import minute


SLUG = "highest-temperature-in-london-on-december-2-2026-13c"
CHUNK = "1796206591579"
NEXT = "1796207220684"
REDUCTIONS = {
    CHUNK: "fe0eaab13284ef394b3eba8f53d2f5f82be1f6ddccccc7f88535b447f4bb5410",
    NEXT: "38e88b18858d495430c531e810809e8b9b07d0fd16924550a20a7db19022db9c",
}


def report():
    for chunk, expected in REDUCTIONS.items():
        if digest(ROOT / "reduced" / f"{chunk}.json") != expected:
            raise ValueError("sealed reduction changed")
    (saved,) = json.loads((ROOT / "reduced" / f"{CHUNK}.json").read_bytes())["facts"]
    (fact,) = [
        r["f"] for r in read_feed(ROOT / CHUNK / "metar.jsonl.gz") if r["t"] == "fact"
    ]
    if any(saved.get(k) != v for k, v in fact.items()):
        raise ValueError("raw METAR and sealed reduction differ")
    nominal, received = fact["source_ms"], fact["received_ms"]
    marks = {
        "previous_station_read": fact["previous_ms"],
        "nominal_minus_60s": nominal - 60000,
        "nominal": nominal,
        "nominal_plus_60s": nominal + 60000,
        "receipt_minus_60s": received - 60000,
        "receipt": received,
    }
    views = []
    with transfer_lock(DATA):
        for chunk in REDUCTIONS:
            market, view = inspect(
                chunk, marks if chunk == CHUNK else {}, SLUG, include_quotes=True
            )
            if not (
                market["condition_id"] == fact["condition_id"]
                and market["tokens"]["No"] == fact["token"]
                and fact["outcome"] == "No"
                and market["station"] == "EGLC"
                and market["source"] == fact["source"]
                and (market["op"], market["threshold"]) == ("exact", 13)
            ):
                raise ValueError(
                    "source fact does not match the direct London NO market"
                )
            if view["file_order_reversals"] or any(
                tag == "gap" for tag, _ in view["connection_markers"]
            ):
                raise ValueError("gap or reversed receive times inside a segment")
            views.append(view)
    view, following = views
    end = view["last_frame"]
    if (
        not view["first_frame"]
        <= min(marks.values())
        <= max(marks.values())
        < end
        < received + 60000
        < following["first_frame"]
    ):
        raise ValueError("unexpected coverage around the two anchors")
    quotes = view["bbo_changes"]["No"]
    baseline = view["observed"]["nominal"]["sides"]["No"]["bid_ask"][1][0]
    first_changed = next(
        (t, q)
        for t, _, q in quotes
        if t > nominal and q is not None and q[1] != baseline
    )
    last_offer = max(
        t for t, _, q in quotes if t <= received and q is not None and q[1] is not None
    )
    first_no_offer = next(
        t for t, _, q in quotes if t > last_offer and q is not None and q[1] is None
    )
    first_trade = next(
        row for row in view["prints"] if row[0] > nominal and row[1] == "No"
    )
    return dict(
        slug=SLUG,
        condition_id=fact["condition_id"],
        no_token=fact["token"],
        prior_high=fact["prior_daily_high"],
        observed_high=fact["source_value"],
        source=utc(nominal),
        receipt=utc(received),
        source_to_receipt_ms=received - nominal,
        poll_interval_ms=saved["poll_interval_ms"],
        protocol=saved["first_reaction"],
        paper=saved["paper"],
        anchors={
            key: [utc(marks[key]), val["sides"]["No"]]
            for key, val in view["observed"].items()
        },
        first_changed_ask_after_nominal=[utc(first_changed[0]), first_changed[1]],
        first_direct_print_after_nominal=[utc(first_trade[0]), *first_trade[1:]],
        first_direct_print_to_receipt_ms=received - first_trade[0],
        first_absent_ask_after_last_offer=utc(first_no_offer),
        windows={
            "before_nominal": minute(view, nominal - 60000, nominal),
            "after_nominal": minute(view, nominal, nominal + 60000),
            "before_receipt": minute(view, received - 60000, received),
            "after_receipt_until_last_frame": minute(view, received, end),
        },
        unobserved_tail_after_receipt_ms=received + 60000 - end,
        segments={
            k: dict(
                first=utc(v["first_frame"]),
                last=utc(v["last_frame"]),
                sha256=v["sha256"],
            )
            for k, v in zip(REDUCTIONS, views, strict=True)
        },
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, default=str))
