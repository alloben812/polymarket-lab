"""Verify the five noon source observations, direct books and signed prints on Dec 2."""

from collections import Counter, defaultdict
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import read_feed, top, update
from latency.sources.first_reaction import Tape
from .dec01_noon_strikes import source_audit
from .recorder_recovery_check import ROOT, fingerprint

SEGMENT = 1796230564225
ANCHOR = 1796230800000
COUNTER = "elon-musk-of-tweets-november-30-december-2-2026"
SOURCE_SHA = "f8564fe6eda5574133e6753ab8cd5619c86a0df93e0e464a3314d5d58ff352ce"


def market_audit(markets, facts, observed):
    tokens = {f["token"]: f for f in facts}
    tape = Tape(tokens)
    measured_asks = {f["token"]: [] for f in observed}
    books, states, prints = {}, defaultdict(list), defaultdict(list)
    gaps, first_wire = [], None
    for r in read_feed(ROOT / str(SEGMENT) / "book.jsonl.gz"):
        t, tag = r["ms"], r["t"]
        tape.accept(r)
        if tag in ("gap", "segment"):
            gaps.append([t, tag])
            books.clear()
        if first_wire is None and tag in ("heartbeat", "market"):
            first_wire = t
        event = r.get("e", {})
        token = event.get("asset_id")
        if token not in tokens:
            continue
        kind = event["event_type"]
        if token in measured_asks:
            if kind == "book":
                measured_asks[token].append(
                    (t, "book", {x["price"]: x["size"] for x in event["asks"]})
                )
            elif kind == "price_change":
                updates = {
                    x["price"]: x["size"]
                    for x in event["price_changes"]
                    if x["side"] == "SELL"
                }
                if updates:
                    measured_asks[token].append((t, "price_change", updates))
        if kind == "last_trade_price":
            prints[token].append([t, event])
        if kind not in ("book", "price_change", "best_bid_ask"):
            continue
        if kind == "book":
            books[token] = {"bid": {}, "ask": {}}
        book = books.get(token)
        if book is not None:
            update(book, event)
        quote, sizes = tape.previous.get(token), None
        if (
            token in tape.books
            and book is not None
            and quote is not None
            and quote == top(book)
        ):
            sizes = [book[k].get(px) for k, px in zip(("bid", "ask"), quote)]
        state = [quote, sizes]
        if not states[token] or states[token][-1][1] != state:
            states[token].append([t, state])
    if tape.clock_reversal or any(tag == "gap" for _, tag in gaps):
        raise ValueError("Clock or connection gap in market stream")
    depth, events = {}, []
    for f in facts:
        token, at = f["token"], f["received_ms"]
        if not first_wire < at - 60_000 < at + 60_000 <= tape.confirmed:
            raise ValueError("Incomplete surrounding minute")
        m = markets[f["condition_id"]]
        history = states[token]
        snapshot = next((s for t, s in reversed(history) if t <= at), None)
        depth[m["slug"]] = snapshot
        if f not in observed:
            continue
        trade = f["first_reaction"]["trade"]
        (raw,) = [e for t, e in prints[token] if t == trade["received_ms"]]
        lo, hi = f["source_time_bounds_ms"]
        price_key = raw["price"]
        sizes = [
            [t, kind, levels.get(price_key, "0")]
            for t, kind, levels in measured_asks[token]
            if kind == "book" or price_key in levels
        ]
        events.append(
            dict(
                slug=m["slug"],
                source_side=f["outcome"],
                source_received_ms=at,
                raw_print=raw,
                latest_explicit_ask_size_at_print_price_before_or_at_source=next(
                    (row for row in reversed(sizes) if row[0] <= at), None
                ),
                next_explicit_ask_size_at_print_price_after_source=next(
                    (row for row in sizes if row[0] > at), None
                ),
                print_received_ms=trade["received_ms"],
                lag_ms=trade["lag_ms"],
                rounding_bounds_ms=trade["lag_bounds_ms"],
                since_exchange_close_ms=[
                    trade["received_ms"] - hi,
                    trade["received_ms"] - lo,
                ],
                aggressor=trade["aggressor"],
                direct_before_print=next(
                    (s for t, s in reversed(history) if t < trade["received_ms"]), None
                ),
                direct_price_and_size_after_source_250ms=next(
                    (s for t, s in reversed(history) if t <= at + 250), None
                ),
                direct_changes_around_close=[
                    [t, s] for t, s in history if lo - 100 <= t <= at + 500
                ],
            )
        )
    classes = Counter()
    for snap in depth.values():
        prices, sizes = snap if snap else (None, None)
        if prices is None:
            classes["no_reconcilable_bbo"] += 1
        elif prices[1] is None:
            classes["no_ask"] += 1
        elif sizes is None:
            classes["ask_without_reconcilable_size"] += 1
        else:
            classes["ask_with_reconcilable_size"] += 1
    return dict(
        frame_bounds=[first_wire, tape.confirmed],
        markers=gaps,
        direct_at_receipt=depth,
        direct_at_receipt_counts=classes,
        measured_prints=events,
    )


def report():
    root = ROOT / "reduced" / f"{SEGMENT}.json"
    if fingerprint(root) != SOURCE_SHA:
        raise ValueError("Sealed source changed")
    with transfer_lock(DATA):
        receipt, markets, facts, observed = source_audit(SEGMENT, ANCHOR, COUNTER)
        primary = market_audit(markets, facts, observed)
    return {**receipt, **primary}


if __name__ == "__main__":
    print(json.dumps(report(), default=str, indent=2, sort_keys=True))
