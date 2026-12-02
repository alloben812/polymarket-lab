"""Compare four Beijing brackets at the Dec 3 local-day METAR with their direct NO books."""

from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.sources.analyze import paper, read_feed, top, update
from latency.sources.first_reaction import Tape
from .ankara_1c_check import ROOT, digest
from .beijing_8c_check import utc

CHUNKS = {
    "1796228639818": "b78cfc55312adc5bfc7e135efbc9ada1dd66627c08e9e82d9108ab354e39c95f",
    "1796229280005": "f7472f56a34797e8ec097dee47d841cb820282cc7af8b0b0b7c6f6996af8141f",
}
EVENT = "highest-temperature-in-beijing-on-december-3-2026"


def market_views(folder, markets, at, earlier_poll):
    tokens = {
        tok: (m["threshold"], side)
        for m in markets
        for side, tok in m["tokens"].items()
    }
    tape = Tape(tokens)
    levels, snapshots, prints = {}, defaultdict(list), defaultdict(list)
    gaps, first_wire = [], None
    for r in read_feed(folder / "book.jsonl.gz"):
        t, tag = r["ms"], r["t"]
        tape.accept(r)
        if tag in ("gap", "segment"):
            gaps.append([tag, t])
            levels.clear()
        if first_wire is None and tag in ("heartbeat", "market"):
            first_wire = t
        e = r.get("e", {})
        tok = e.get("asset_id")
        if tok not in tokens:
            continue
        strike, side = tokens[tok]
        kind = e["event_type"]
        if kind == "last_trade_price":
            prints[strike].append(
                [
                    utc(t),
                    t - at,
                    side,
                    e["side"],
                    e["price"],
                    e["size"],
                    e.get("fee_rate_bps"),
                ]
            )
        if side != "No" or kind not in ("book", "price_change", "best_bid_ask"):
            continue
        if kind == "book":
            levels[tok] = {"bid": {}, "ask": {}}
        book = levels.get(tok)
        if book is not None:
            update(book, e)
        quote = tape.previous.get(tok)
        sizes = None
        if (
            tok in tape.books
            and book is not None
            and quote is not None
            and quote == top(book)
        ):
            sizes = [book[k].get(px) for k, px in zip(("bid", "ask"), quote)]
        state = [quote, sizes]
        if not snapshots[strike] or snapshots[strike][-1][1] != state:
            snapshots[strike].append([t, state])
    if tape.clock_reversal or any(tag == "gap" for tag, _ in gaps):
        raise ValueError("A clock reversal or connection gap interrupts the diagnostic")
    if not first_wire <= at - 60_000 < at + 60_000 <= tape.confirmed:
        raise ValueError("Incomplete minute either side of the anchor")
    marks = {"minus_60s": at - 60_000, "anchor": at, "plus_60s": at + 60_000}
    if earlier_poll is not None:
        marks["previous_poll"] = earlier_poll
    result = {}
    for m in markets:
        strike = m["threshold"]
        history = snapshots[strike]
        book_at = {}
        for key, mark in marks.items():
            obs = next((state for t, state in reversed(history) if t <= mark), None)
            book_at[key] = obs
        window = [p for p in prints[strike] if -60_000 < p[1] <= 60_000]
        item = dict(
            direct_no_price_and_size=book_at, prints_within_minute_each_side=window
        )
        if strike == 6:
            changes = [[t, state] for t, state in history if at < t <= at + 60_000]
            item["first_direct_no_change_after_anchor"] = (
                changes[0] if changes else None
            )
            if earlier_poll is not None:
                ((_, ask), (_, size)) = book_at["anchor"]
                if ask != Decimal("0.999") or size != Decimal("624.46"):
                    raise ValueError("Shown offer changed")
                ask_depth = [book_at["anchor"], *(state for _, state in changes)]
                if any(
                    prices is None or sizes is None or prices[1] != ask
                    for prices, sizes in ask_depth
                ):
                    raise ValueError(
                        "The best ask changed or depth was interrupted after receipt"
                    )
                item["minimum_shown_at_same_ask_next_60s"] = min(
                    sizes[1] for _, sizes in ask_depth
                )
                scenarios = {}
                for budget in (20, 50):
                    buy = paper({ask: size}, budget, m["fee_rate"])
                    cost = Decimal(str(buy["cost"])) + Decimal(str(buy["fee"]))
                    scenarios[budget] = dict(
                        **buy,
                        net_if_no_pays_one_usd=Decimal(str(buy["shares"])) - cost,
                        net_if_no_pays_zero_usd=-cost,
                    )
                item["conditional_on_buy_at_shown_ask"] = scenarios
        result[strike] = item
    return dict(frame_bounds=[utc(first_wire), utc(tape.confirmed)], markets=result)


def report():
    receipt_key = next(reversed(CHUNKS))
    facts = [
        r["f"]
        for r in read_feed(ROOT / receipt_key / "metar.jsonl.gz")
        if r["t"] == "fact"
    ]
    if len(facts) != 4 or {f["moment"] for f in facts} != {"ZBAA/1796229000"}:
        raise ValueError("Unexpected METAR fact set")
    first = facts[0]
    results = {}
    with transfer_lock(DATA):
        for chunk, expected in CHUNKS.items():
            receipt = ROOT / "reduced" / f"{chunk}.json"
            if digest(receipt) != expected:
                raise ValueError("Sealed reduction changed")
            saved = json.loads(receipt.read_bytes())
            folder = ROOT / chunk
            hashes = {"manifest.json": saved["manifest_sha256"]}
            hashes.update(
                (n, saved["files"][n]) for n in ("book.jsonl.gz", "metar.jsonl.gz")
            )
            for name, h in hashes.items():
                if digest(folder / name) != h:
                    raise ValueError(f"Changed raw input {chunk}/{name}")
            manifest = json.loads((folder / "manifest.json").read_bytes())
            cids = {f["condition_id"]: f for f in facts}
            markets = [m for m in manifest["markets"] if m["condition_id"] in cids]
            if {m["threshold"] for m in markets} != {3, 4, 5, 6}:
                raise ValueError("Expected four brackets in both captures")
            for m in markets:
                f = cids[m["condition_id"]]
                if sha256(m["rules"].encode()).hexdigest() != m["rules_sha256"]:
                    raise ValueError("Contract rules changed")
                if (m["op"], f["source_value"], m["fee_rate"], m["delay_s"]) != (
                    "or below" if m["threshold"] == 3 else "exact",
                    7,
                    0.01,
                    None,
                ):
                    raise ValueError("Unexpected rule, reading, fee or delay")
                if (
                    m["event"],
                    m["station"],
                    m["local_day"],
                    m["tokens"]["No"],
                    f["outcome"],
                ) != (EVENT, "ZBAA", "2026-12-03", f["token"], "No"):
                    raise ValueError("Market and observation binding differ")
            latest = chunk == receipt_key
            at = first["received_ms"] if latest else first["source_ms"]
            results[chunk] = market_views(
                folder, markets, at, first["previous_ms"] if latest else None
            )
            if latest:
                if len(saved["facts"]) != len(facts) or any(
                    any(f[k] != v for k, v in cids[f["condition_id"]].items())
                    for f in saved["facts"]
                ):
                    raise ValueError("Reduced and original facts differ")
                protocol = {
                    f["key"]: {
                        k: f[k]
                        for k in (
                            "first_reaction",
                            "receipt_baseline_diagnostic",
                            "missing_inputs",
                            "paper",
                        )
                    }
                    for f in saved["facts"]
                }
    return dict(
        fact=first,
        source_rows=len(facts),
        nominal_to_receipt_ms=first["received_ms"] - first["source_ms"],
        polling_interval_ms=first["received_ms"] - first["previous_ms"],
        reductions=CHUNKS,
        protocol=protocol,
        views=results,
    )


if __name__ == "__main__":
    print(json.dumps(report(), default=str, indent=2, sort_keys=True))
