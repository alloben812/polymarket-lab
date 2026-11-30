"""Replay a finished interval. Append only reduced observations, including censored ones."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
import gzip
import json
from pmlab.fees import taker_fee
from latency.sources import first_reaction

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


DEPTH_FIELDS = (
    "old_usd_at_receipt",
    "old_usd_at_arrival",
    "old_shares_at_receipt",
    "old_shares_at_arrival",
    "paper",
)


def evaluate(m, f, events, boundary, book_end):
    at, reference = f["received_ms"], f["source_ms"]
    result = {**f, "lag_ms": None, **dict.fromkeys(DEPTH_FIELDS)}
    result["missing_inputs"] = [k for k in ("delay_s", "fee_rate") if m.get(k) is None]
    previous = f.get("previous_ms")
    if type(previous) is int and previous < at:
        result["poll_interval_ms"] = at - previous
    if m.get("kind") == "binance" and f.get("source_timing") == "binance_clock_bracket":
        result["bounded_timing"] = binance_timing(result, m, events, boundary, book_end)
    if type(reference) is int and at - 60_000 <= reference <= at:
        return replay(
            result, m, reference, reference + 60_000, events, boundary, book_end
        )

    result["quality"] = "source_clock_missing_or_outside_60s"
    # Report visible depth at both ends of the polling interval independently.
    # A receipt-relative limit can describe a feasible order even when the last poll was stale.
    baselines = {"receipt_baseline_diagnostic": at}
    if type(previous) is int and previous < at:
        baselines["previous_reading_diagnostic"] = previous
    for name, base in baselines.items():
        proxy = replay(result.copy(), m, base, at + 60_000, events, boundary, book_end)
        result[name] = {
            **{k: proxy.get(k) for k in DEPTH_FIELDS},
            "base_ms": base,
            "quality": proxy["quality"],
            "old_ask": proxy.get("old_ask"),
        }
    return result


def binance_timing(result, m, events, boundary, book_end):
    """Test attribution for every possible local time of an exact UTC candle close."""
    close, at = result["source_ms"], result["received_ms"]
    bounds = result.get("source_time_bounds_ms")
    if (
        result.get("source") != "Binance Spot closed 1m candle"
        or result.get("final") is not True
        or type(close) is not int
        or close != m.get("end_ms")
        or close % 60000
        or not isinstance(bounds, (tuple, list))
        or len(bounds) != 2
        or any(type(t) is not int for t in bounds)
        or not at - 60000 <= bounds[0] <= bounds[1] <= at
    ):
        return {"quality": "invalid_candle_clock_bounds"}
    lo, hi = bounds
    # Baselines are sampled immediately before each candidate timestamp. Verify
    # the entire book stays unchanged across every frame up to and including hi.
    # Then every intermediate anchor sees the same book, and a move after hi that's
    # inside the earliest 60s horizon is also inside every later candidate horizon.
    early = replay(
        result.copy(), m, lo, lo + 60000, events, boundary, book_end, stable_through=hi
    )
    if early["quality"] != "observed":
        return {"quality": early["quality"]}
    late = replay(result.copy(), m, hi, hi + 60000, events, boundary, book_end)
    if late["quality"] != "observed":
        return {"quality": late["quality"]}
    move = early["first_move_ms"]
    if move > book_end:
        return {"quality": "overlap_or_incomplete_capture"}
    if move <= hi or move != late["first_move_ms"]:
        return {"quality": "ambiguous_first_move"}
    # Both receipt timestamps are floored local milliseconds. The measured signal
    # is the local arrival of the candle message, not its scheduled publication.
    lag = at - move
    return {
        "quality": "verified",
        "first_move_ms": move,
        "lag_bounds_ms": [lag - 1, lag + 1],
    }


def replay(
    result, m, reference, deadline, events, boundary, book_end, stable_through=None
):
    at = result["received_ms"]
    # METAR observation time can predate its public issuance by minutes; censor rather than claim a lead.
    if boundary <= at or book_end < at:
        result["quality"] = "overlap_or_incomplete_capture"
        return result
    delay = m.get("delay_s")
    arrival = None if delay is None else at + round(float(delay) * 1000) + 250
    cutoff = min(deadline, boundary - 1)
    if cutoff < at:
        result["quality"] = "observation_window_ended"
        return result
    book = {"bid": {}, "ask": {}}
    synced = False
    baseline = stable_book = None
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
            if stable_through is not None:
                stable_book = {side: levels.copy() for side, levels in book.items()}
            prev = baseline
            cap = baseline[1]
            if cap is None:
                result["quality"] = "no_pre_fact_ask"
                return result
            continue
        if row == "receipt":
            receipt = available(book, cap)
            continuous = receipt.copy()
            result["old_shares_at_receipt"] = float(sum(receipt.values()))
            result["old_usd_at_receipt"] = float(sum(p * q for p, q in receipt.items()))
            continue
        if row == "arrive":
            levels = available(book, cap)
            result["old_shares_at_arrival"] = float(sum(levels.values()))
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
        if stable_book is not None and ts <= stable_through and book != stable_book:
            result["quality"] = "anchor_book_changed"
            return result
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


def market_bindings(manifest):
    markets = {}
    for base in manifest["markets"]:
        for source in [base, *(base.get("sources") or [])]:
            m = {**base, **source}
            if m.get("source"):
                markets[(m["condition_id"], m["source"])] = m
    return markets


def reaction_tape(markets, facts):
    return first_reaction.Tape(
        token
        for f in facts
        for token in markets[(f["condition_id"], f["source"])]["tokens"].values()
    )


def reduce_chunk(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    markets = market_bindings(manifest)
    done = json.loads((folder / "done.json").read_text())
    facts = []
    # Keep daily counters and reasons even in intervals with no transitions.
    source_activity = {}
    seen = set()
    for channel in ("sports", "binance", "metar", "openliga", "xtracker", "usgs"):
        for row in read_feed(folder / (channel + ".jsonl.gz")):
            day = (
                datetime.fromtimestamp(row["ms"] / 1000, timezone.utc)
                .date()
                .isoformat()
            )
            activity = source_activity.setdefault(day, {}).setdefault(
                channel, {"counts": {}, "reasons": {}}
            )
            counts = activity["counts"]
            kind = row["t"]
            counts[kind] = counts.get(kind, 0) + 1
            if row.get("reason") or row.get("code"):
                reason = "/".join(str(row[k]) for k in ("reason", "code") if row.get(k))
                reasons = activity["reasons"]
                reasons[reason] = reasons.get(reason, 0) + 1
            if kind == "fact":
                facts.append(row["f"])
    # Retransmission must not end the matching window for the original observation.
    unique = []
    for f in sorted(facts, key=lambda f: f["received_ms"]):
        key = (f["condition_id"], f["source"], f["key"])
        if key not in seen:
            unique.append(f)
            seen.add(key)
    facts = unique
    reaction = reaction_tape(markets, facts)
    tapes = {f["token"]: [] for f in facts}
    last = 0
    by_type = defaultdict(int)
    for r in read_feed(folder / "book.jsonl.gz"):
        reaction.accept(r)
        ts = r["ms"]
        if r["t"] in ("segment", "gap"):
            # Failed heartbeat can be reported seconds after the last confirmed frame.
            gap_ts = ts
            if r["t"] == "gap" and last:
                last_confirmed = r.get("uncertain_since", last)
                if isinstance(last_confirmed, int):
                    gap_ts = min(ts, last_confirmed + 1)
            for tape in tapes.values():
                tape.append((gap_ts, None))
            if r["t"] == "segment":
                last = ts
        if r["t"] in ("market", "heartbeat"):
            last = ts
        if r["t"] == "market":
            e = r["e"]
            by_type[e["event_type"]] += 1
            if e["asset_id"] in tapes:
                tapes[e["asset_id"]].append((ts, e))
    measured = first_reaction.reductions(markets, facts, reaction, done["end"])
    observations = []
    next_fact = {}
    same_ms = Counter((f["condition_id"], f["source"], f["received_ms"]) for f in facts)
    for f in reversed(facts):
        key = (f["condition_id"], f["source"])
        cutoff = next_fact.get(key, done["end"] + 1)
        if same_ms[(*key, f["received_ms"])] > 1:
            cutoff = f["received_ms"]
        result = evaluate(markets[key], f, tapes[f["token"]], cutoff, last)
        result["first_reaction"] = measured[first_reaction.fact_id(f)]
        observations.append(result)
        clock = f["source_ms"]
        at = f["received_ms"]
        next_fact[key] = (
            clock if type(clock) is int and at - 60_000 <= clock <= at else at
        )
    return {
        "start": manifest["start"],
        "end": done["end"],
        "families": sorted({m["family"] for m in markets.values()}),
        "markets": len({cid for cid, _ in markets}),
        "source_activity": source_activity,
        "source_counters_status": "recorded",
        "first_reaction_version": 1,
        "first_reaction_counts": first_reaction.coverage_counts(observations),
        "source_kinds": sorted({m["kind"] for m in markets.values()}),
        "source_groups": sorted(
            {(m["family"], m["source"], m["independent"]) for m in markets.values()}
        ),
        "selection": manifest["selection"],
        "counts": dict(by_type),
        "errors": done["errors"],
        "facts": list(reversed(observations)),
    }
