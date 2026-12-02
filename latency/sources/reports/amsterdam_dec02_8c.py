"""Audit the Amsterdam 8 °C direct NO quote and the depth discrepancy on Dec 2."""

from decimal import Decimal
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import read_feed, top, update
from .ankara_1c_check import ROOT, digest, inspect
from .beijing_8c_check import utc


CHUNK = "1796210367754"
EVENT = "highest-temperature-in-amsterdam-on-december-2-2026"
REDUCTION = "43f8486640cf40baa840cee8b48b02edd7d6e50a1bfa3675bb613c5331090a19"


def direct_updates(token, marks):
    book = {"bid": {}, "ask": {}}
    conflicts, snapshots, sizes = [], [], []
    for index, row in enumerate(read_feed(ROOT / CHUNK / "book.jsonl.gz")):
        event = row.get("e", {})
        if event.get("asset_id") != token:
            continue
        stamp, kind = row["ms"], event["event_type"]
        if kind == "book":
            snapshots.append(utc(stamp))
        update(book, event)
        changes = event.get("price_changes", [])
        announced = changes[-1] if changes else event
        if "best_bid" not in announced or "best_ask" not in announced:
            continue
        bid, ask = (Decimal(announced[k]) for k in ("best_bid", "best_ask"))
        best = tuple(None if px in (0, 1) else px for px in (bid, ask))
        if top(book) != best:
            conflicts.append([utc(stamp), index, kind, top(book), best])
        sizes.extend(
            (stamp, index, x["price"], x["size"])
            for x in changes
            if x["side"] == "BUY"
            and Decimal(x["price"]) == bid
            and Decimal(x["size"]) > 0
        )
    updates = {}
    for key, at in marks.items():
        eligible = [r for r in sizes if r[0] <= at]
        if eligible:
            stamp, index, price, size = eligible[-1]
            updates[key] = [utc(stamp), index, price, size]
    return dict(
        full_book_receipts=snapshots,
        first_depth_disagreement=next(iter(conflicts), None),
        latest_explicit_best_bid_size=updates,
    )


def report():
    path = ROOT / "reduced" / f"{CHUNK}.json"
    if digest(path) != REDUCTION:
        raise ValueError("sealed reduction differs")
    (saved,) = (
        f for f in json.loads(path.read_bytes())["facts"] if f["event"] == EVENT
    )
    (fact,) = (
        r["f"]
        for r in read_feed(ROOT / CHUNK / "metar.jsonl.gz")
        if r["t"] == "fact" and r["f"]["event"] == EVENT
    )
    if any(saved.get(k) != v for k, v in fact.items()):
        raise ValueError("METAR and reduction disagree")
    marks = {"nominal": fact["source_ms"], "received": fact["received_ms"]}
    with transfer_lock(DATA):
        market, view = inspect(CHUNK, marks, EVENT + "-8c", include_quotes=True)
        if (
            market["condition_id"],
            market["tokens"]["No"],
            market["source"],
            market["station"],
            market["op"],
            market["threshold"],
            fact["outcome"],
        ) != (
            fact["condition_id"],
            fact["token"],
            fact["source"],
            "EHAM",
            "exact",
            8,
            "No",
        ):
            raise ValueError("direct token, rule or station differs")
        direct = direct_updates(fact["token"], marks)
    if view["file_order_reversals"] or any(
        tag == "gap" for tag, _ in view["connection_markers"]
    ):
        raise ValueError("segment has a clock reversal or gap")
    if (
        not view["first_frame"]
        <= marks["nominal"] - 60000
        < marks["received"] + 60000
        <= view["last_frame"]
    ):
        raise ValueError("incomplete sixty-second intervals")
    return dict(
        market=market["slug"],
        direct_no=fact["token"],
        previous_high=fact["prior_daily_high"],
        new_high=fact["source_value"],
        anchors={k: utc(t) for k, t in marks.items()},
        previous_read=utc(fact["previous_ms"]),
        source_to_mac_ms=marks["received"] - marks["nominal"],
        poll_interval_ms=saved["poll_interval_ms"],
        receive_diagnostic=saved["receipt_baseline_diagnostic"]["quality"],
        first_reaction=saved["first_reaction"],
        paper=saved["paper"],
        frame_interval=[utc(view["first_frame"]), utc(view["last_frame"])],
        direct_no_bbo_changes=[[utc(t), px] for t, _, px in view["bbo_changes"]["No"]],
        quote_at_marks={
            k: r["sides"]["No"]["bid_ask"] for k, r in view["observed"].items()
        },
        trade_messages=view["prints"],
        direct_depth=direct,
        hashes=view["sha256"],
    )


if __name__ == "__main__":
    print(json.dumps(report(), default=str, sort_keys=True, indent=2))
