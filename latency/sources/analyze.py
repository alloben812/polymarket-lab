"""Replay a finished interval. Append only reduced observations, including censored ones."""

from collections import defaultdict
from decimal import Decimal
import gzip
import json
from pmlab.fees import taker_fee

D = Decimal


def read_feed(path):
    if path.exists():
        with gzip.open(path, "rt") as f:
            for line in f:
                yield json.loads(line)


def top(book):
    return (max(book["bid"], default=None), min(book["ask"], default=None))


def update(book, e):
    kind = e["event_type"]
    if kind == "book":
        for side in ("bid", "ask"):
            book[side] = {
                D(x["price"]): D(x["size"]) for x in e[side + "s"] if D(x["size"]) > 0
            }
        return True
    if kind == "price_change":
        for x in e["price_changes"]:
            side = book["bid" if x["side"] == "BUY" else "ask"]
            price, size = D(x["price"]), D(x["size"])
            if size:
                side[price] = size
            else:
                side.pop(price, None)
    return False


def available(book, cap):
    return {p: q for p, q in book["ask"].items() if p <= cap}


def paper(levels, budget, rate):
    cash = D(str(budget))
    shares = cost = fees = D(0)
    for p, offered in sorted(levels.items()):
        if p <= 0:
            continue
        per_share = p + D(str(rate)) * p * (1 - p)
        size = min(offered, cash / per_share)
        gross = size * p
        fee = D(str(taker_fee(float(size), float(p), rate)))
        if gross + fee > cash:
            size = max(D(0), (cash - fee) / p)
            gross = size * p
            fee = D(str(taker_fee(float(size), float(p), rate)))
        if size <= 0:
            continue
        shares += size
        cost += gross
        fees += fee
        cash -= gross + fee
        if cash < D("0.00001"):
            break
    return {
        "shares": round(float(shares), 6),
        "cost": round(float(cost), 6),
        "fee": round(float(fees), 5),
    }


def evaluate(m, f, events, boundary, book_end):
    at = f["received_ms"]
    reference = f["source_ms"]
    result = {
        **f,
        "lag_ms": None,
        "old_usd_at_receipt": None,
        "old_usd_at_arrival": None,
        "paper": None,
    }
    if reference is None or reference > at or reference < at - 60000:
        result["quality"] = "source_clock_missing_or_outside_60s"
        return result
    # METAR observation time can predate its public issuance by minutes; censor rather than claim a lead.
    if boundary <= at or book_end < at:
        result["quality"] = "overlap_or_incomplete_capture"
        return result
    delay = m.get("delay_s")
    arrival = None if delay is None else at + round(float(delay) * 1000) + 250
    cutoff = min(reference + 60000, boundary)
    if cutoff <= at:
        result["quality"] = "observation_window_ended"
        return result
    book = {"bid": {}, "ask": {}}
    synced = False
    baseline = None
    cap = None
    prev = None
    receipt = continuous = None
    moved = any_move = gone = None
    # Baseline precedes same-ms updates. Receipt and arrival snapshots include them.
    milestones = [(reference, 0, "base"), (at, 2, "receipt")]
    if arrival is not None and arrival <= min(cutoff, book_end):
        milestones.append((arrival, 3, "arrive"))
    timeline = sorted(
        [(ts, 1, i, e) for i, (ts, e) in enumerate(events) if ts <= cutoff]
        + [(ts, priority, -1, stage) for ts, priority, stage in milestones],
        key=lambda x: x[:3],
    )
    for ts, _, _, row in timeline:
        if row == "base":
            if not synced:
                result["quality"] = "no_pre_fact_book"
                return result
            baseline = top(book)
            prev = baseline
            cap = baseline[1]
            if cap is None:
                result["quality"] = "no_pre_fact_ask"
                return result
            continue
        if row == "receipt":
            receipt = available(book, cap)
            continuous = receipt.copy()
            result["old_usd_at_receipt"] = float(sum(p * q for p, q in receipt.items()))
            continue
        if row == "arrive":
            levels = available(book, cap)
            result["old_usd_at_arrival"] = float(sum(p * q for p, q in levels.items()))
            if m["fee_rate"] is not None:
                result["paper"] = {
                    str(b): paper(continuous or {}, b, m["fee_rate"]) for b in (20, 50)
                }
                for fill in result["paper"].values():
                    if m.get("min_order_size") is not None and fill["shares"] < float(
                        m["min_order_size"]
                    ):
                        fill.update(shares=0.0, cost=0.0, fee=0.0)
            continue
        if row is None:
            synced = False
            book = {"bid": {}, "ask": {}}
            if baseline is not None:
                result["quality"] = "gap_after_baseline"
                return result
            continue
        if row["event_type"] not in ("book", "price_change", "best_bid_ask"):
            continue
        if row["event_type"] == "book":
            synced = update(book, row)
        elif synced:
            update(book, row)
        if not synced:
            continue
        now = top(book)
        announced = (
            row["price_changes"][-1] if row["event_type"] == "price_change" else row
        )
        for n, k in enumerate(("best_bid", "best_ask")):
            if k not in announced:
                continue
            authoritative = D(announced[k])
            if (authoritative if authoritative not in (0, 1) else None) != now[n]:
                synced = False
        if not synced:
            if baseline is not None:
                result["quality"] = "unreconciled_book"
                return result
            continue
        if baseline is None:
            continue
        if any_move is None and now != prev:
            any_move = ts
        is_rise = (
            (baseline[0] is not None and now[0] is not None and now[0] > baseline[0])
            or now[1] is None
            or now[1] > cap
        )
        if moved is None and is_rise:
            moved = ts
        if gone is None and not available(book, cap):
            gone = ts
        if continuous is not None and arrival is not None and ts <= arrival:
            for p in list(continuous):
                continuous[p] = min(continuous[p], book["ask"].get(p, 0))
        prev = now
    result.update(
        first_move_ms=moved,
        first_any_move_ms=any_move,
        old_ask_gone_ms=gone,
        old_ask=str(cap),
        lag_ms=at - moved if moved is not None else None,
    )
    result["quality"] = (
        "observed"
        if moved is not None
        else ("right_censored" if book_end < cutoff else "no_directed_move_in_window")
    )
    return result


def reduce_chunk(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    markets = {m["condition_id"]: m for m in manifest["markets"]}
    done = json.loads((folder / "done.json").read_text())
    facts = []
    for channel in ("sports", "binance", "metar", "openliga", "xtracker", "usgs"):
        facts.extend(
            r["f"]
            for r in read_feed(folder / (channel + ".jsonl.gz"))
            if r["t"] == "fact"
        )
    facts.sort(key=lambda f: f["received_ms"])
    tapes = {f["token"]: [] for f in facts}
    last = 0
    by_type = defaultdict(int)
    for r in read_feed(folder / "book.jsonl.gz"):
        ts = r["ms"]
        if r["t"] in ("segment", "gap"):
            for tape in tapes.values():
                tape.append((ts, None))
            if r["t"] == "segment":
                last = ts
        if r["t"] in ("market", "heartbeat"):
            last = ts
        if r["t"] == "market":
            e = r["e"]
            by_type[e["event_type"]] += 1
            if e["asset_id"] in tapes:
                tapes[e["asset_id"]].append((ts, e))
    observations = []
    next_fact = {}
    for f in reversed(facts):
        condition = f["condition_id"]
        cutoff = next_fact.get(condition, done["end"] + 1)
        result = evaluate(markets[condition], f, tapes[f["token"]], cutoff, last)
        observations.append(result)
        next_fact[condition] = f["received_ms"]
    return {
        "start": manifest["start"],
        "end": done["end"],
        "families": sorted({m["family"] for m in markets.values()}),
        "markets": len(markets),
        "selection": manifest["selection"],
        "counts": dict(by_type),
        "errors": done["errors"],
        "facts": list(reversed(observations)),
    }
