"""Causal independent event detection and execution against the venue-ordered book."""

from bisect import bisect_left, bisect_right
from statistics import median
from itertools import groupby
from math import isclose
from operator import itemgetter

EPS = 1e-9
HOUR = 3_600_000


def moves(prints, lo, hi, delay):
    """Tuples (receive ms, venue ms, ordinal, implied outcome-0 price)."""
    prints = sorted(prints, key=lambda p: p[:3])
    times = [p[0] for p in prints]
    blocked = -1
    for t, group in groupby(prints, key=itemgetter(0)):
        if t < lo or t >= hi or t <= blocked:
            continue
        group = list(group)
        left = bisect_left(times, t - 300000)
        right = bisect_left(times, t)
        if right - left < 5:
            continue
        past = [p[3] for p in prints[left:right]]
        if max(past) - min(past) > 0.04 + EPS:
            continue
        level = median(past)
        if not 0.05 - EPS <= level <= 0.95 + EPS or not any(
            abs(p[3] - level) >= 0.03 - EPS for p in group
        ):
            continue
        evidence = prints[right : bisect_right(times, t + delay * 1000)]
        distance = max(abs(p[3] - level) for p in evidence)
        extreme = next(p for p in evidence if abs(p[3] - level) >= distance - EPS)
        if abs(extreme[3] - level) < 0.10 - EPS:
            continue
        blocked = t + 600000
        yield dict(
            t0_ms=t,
            level=level,
            extreme=extreme[3],
            confirmation_ms=extreme[0],
            side=1 if extreme[3] > level else 0,
        )


def levels(side):
    return {float(x[0]): float(x[1]) for x in side if x[1] > 0}


def book_at(rows, opening, q):
    """Rows carried in from a partition may arrive after its ending boundary."""
    depth = None
    snapshot = None
    quote = None
    eligible = [r for r in rows if r["rt"] <= q]
    for r in eligible:
        k = (r["ts"], r["ord"])
        if (
            r["kind"] == "book"
            and ("bids" in r and "asks" in r)
            and (snapshot is None or k > snapshot)
        ):
            snapshot = k
            depth = levels(r["bids"]), levels(r["asks"])
        if r["kind"] == "best_bid_ask" and (quote is None or k > quote[0]):
            quote = (k, (r["bb"], r["ba"]))
    if opening and opening["at"] <= q:
        s_ts = opening.get("depth_asof")
        if s_ts is not None and (snapshot is None or s_ts > snapshot[0]):
            snapshot = (s_ts, -1)
            depth = levels(opening["bids"]), levels(opening["asks"])
        b_ts = opening.get("bbo_asof")
        if b_ts is not None and (quote is None or b_ts > quote[0][0]):
            quote = ((b_ts, -1), (opening["bb"], opening["ba"]))
    if depth is None:
        return None, None if quote is None else quote[1]
    for r in sorted(
        (r for r in eligible if r["kind"] == "price_change" and r["ts"] >= snapshot[0]),
        key=lambda r: (r["ts"], r["ord"]),
    ):
        side = depth[0 if r["side"] == "BUY" else 1]
        if r["size"] > 0:
            side[r["px"]] = r["size"]
        else:
            side.pop(r["px"], None)
    return depth, None if quote is None else quote[1]


def walk(levels_, budget=None, quantity=None, limit=None):
    bought = amount = fee_basis = 0.0
    for p, n in levels_:
        if limit is not None and p > limit + EPS:
            break
        take = min(
            n,
            max(0.0, (budget - amount) / p)
            if budget is not None
            else max(0.0, quantity - bought),
        )
        bought += take
        amount += take * p
        fee_basis += take * p * (1 - p)
        if (budget is not None and amount >= budget - EPS) or (
            quantity is not None and bought >= quantity - EPS
        ):
            break
    return bought, amount, fee_basis


def prices(depth, stored, bought, buy):
    bids, asks = depth
    if bought == stored:
        book = asks if buy else bids
    else:
        book = {round(1 - p, 9): n for p, n in (bids if buy else asks).items()}
    return sorted(
        ((p, n) for p, n in book.items() if 0 < p < 1 and n > 0), reverse=not buy
    )


def book_activity(part):
    """Physical partition and local receipt clock; other tokens' snapshots do not count as updates."""
    return {
        k: tuple(
            sorted(r["rt"] for r in part["rows"] if r["kind"] == k and r["token"] == i)
            for i in (0, 1)
        )
        for k in ("price_change", "book")
    }


def select_stored(part, activity, q):
    """Parent NOTES §12 with the live clock: only price-change rows already received can vote."""
    counts = [bisect_right(ts, q) for ts in activity["price_change"]]
    seed = {
        i
        for i, v in part["opening"].items()
        if v.get("depth_asof") is not None and v["at"] <= q
    }
    if counts[0] != counts[1]:
        side = 0 if counts[0] > counts[1] else 1
        if len(seed) == 1 and side not in seed:
            return None, "opening_activity_conflict"
        return side, "most_received_price_changes"
    if counts[0] > 0:
        return None, "ambiguous_book_source"
    if len(seed) == 1:
        return next(iter(seed)), "unique_native_opening_depth"
    seen = seed | {i for i, ts in enumerate(activity["book"]) if bisect_right(ts, q)}
    if not max(counts) and len(seen) == 1:
        return next(iter(seen)), "unique_native_snapshot"
    return None, ("ambiguous_book_source" if seen or max(counts) else "missing_book")


def assess(market, parts, primary, *, collected_until):
    """parts have hour_start, normalized events and per-token opening seeds."""
    start_ms = market["start_ms"]
    boundaries = sorted(part["hour_start"] for part in parts)
    if boundaries != [primary - HOUR, primary, primary + HOUR]:
        raise ValueError("incomplete context")
    rows = [r for p in parts for r in p["rows"]]
    available = sorted(
        r["rt"]
        for r in rows
        if r["kind"] in {"book", "price_change", "best_bid_ask", "last_trade_price"}
    )
    resolved = min(
        (r["rt"] for r in rows if r["kind"] == "market_resolved"), default=float("inf")
    )
    for part in parts:
        if part.get("resolved_opening") or any(
            seed.get("resolved") for seed in part["opening"].values()
        ):
            resolved = min(resolved, part["hour_start"])
    prints = [
        (r["rt"], r["ts"], r["ord"], r["px"] if r["token"] == 0 else 1 - r["px"])
        for r in rows
        if r["kind"] == "last_trade_price"
    ]
    bytoken = {
        s: [
            r
            for r in rows
            if r.get("token") == s
            and r["kind"] in {"book", "price_change", "best_bid_ask"}
        ]
        for s in (0, 1)
    }

    activity = {p["hour_start"]: book_activity(p) for p in parts}

    def state(q):
        part = max(
            (p for p in parts if p["hour_start"] <= q), key=lambda p: p["hour_start"]
        )
        s, source = select_stored(part, activity[part["hour_start"]], q)
        if s is None:
            return None, None, None, source
        book, record = book_at(bytoken[s], part["opening"].get(s), q)
        return s, book, record, source

    events = []
    for d in (5, 30):
        for hit in moves(prints, primary - HOUR + 300000, primary + HOUR, d):
            t = hit["t0_ms"]
            if t < primary:
                continue
            side = hit["side"]
            q = t + (d + 1) * 1000
            exit_q = t + 600000
            if max(q, exit_q) > collected_until:
                raise ValueError("unobserved decision or exit horizon")
            alive = bisect_right(available, q) > bisect_left(available, q - 60000)
            was_resolved = resolved <= q
            stored, book, bbo, book_source = (
                state(q) if not was_resolved else (None, None, None, "resolved")
            )
            checked = book is not None and bbo is not None
            matched = bool(
                checked
                and isclose(max(book[0], default=0), bbo[0], abs_tol=EPS)
                and isclose(min(book[1], default=1), bbo[1], abs_tol=EPS)
            )
            entry = prices(book, stored, side, True) if book else []
            exit_state = (
                state(exit_q) if resolved > exit_q else (None, None, None, "resolved")
            )
            winners = market.get("winner")
            for stake in (50, 500):
                item = {
                    **hit,
                    "match_id": market["match_id"],
                    "market_id": market["cid"],
                    "start_ms": start_ms,
                    "delay_s": d,
                    "stake_usd": stake,
                    "alive": alive,
                    "resolved": was_resolved,
                    "entry_attempted": not was_resolved,
                    "bbo_checked": checked,
                    "bbo_match": matched,
                    "filled": False,
                    "winner": winners,
                    "shares": 0.0,
                    "cost": 0.0,
                    "fee": 0.0,
                    "best_ask": entry[0][0] if entry else None,
                    "average_price": None,
                    "v_hold": None,
                    "v_exit10": None,
                    "stored_token": stored,
                    "stored_token_source": book_source,
                    "exit_stored_token": exit_state[0],
                    "exit_stored_token_source": exit_state[3],
                    "reason": None,
                }
                if was_resolved:
                    item["reason"] = "resolved"
                elif book is None:
                    item["reason"] = (
                        "ambiguous_book_source"
                        if book_source
                        in ("ambiguous_book_source", "opening_activity_conflict")
                        else "missing_book"
                    )
                elif bbo is None:
                    item["reason"] = "missing_quote"
                elif max(book[0], default=0) >= min(book[1], default=1):
                    item["reason"] = "crossed_book"
                elif not entry:
                    item.update(reason="no_ask", v_hold=0.0, v_exit10=0.0)
                else:
                    n, c, basis = walk(entry, budget=stake, limit=entry[0][0] + 0.02)
                    fee = basis * market["rate"]
                    wins = winners == side
                    hold = n * int(wins) - c - fee if winners is not None else None
                    ev = None
                    if resolved <= exit_q:
                        ev = hold
                    elif exit_state[1] is not None and max(
                        exit_state[1][0], default=0
                    ) < min(exit_state[1][1], default=1):
                        sold, usd, fx = walk(
                            prices(exit_state[1], exit_state[0], side, False),
                            quantity=n,
                        )
                        if sold >= n - EPS or winners is not None:
                            ev = (
                                usd
                                - fx * market["rate"]
                                + max(0, n - sold) * int(wins)
                                - c
                                - fee
                            )
                    item.update(
                        filled=n > 0,
                        shares=n,
                        cost=c,
                        fee=fee,
                        average_price=c / n if n else None,
                        v_hold=hold,
                        v_exit10=ev,
                        reason="missing_outcome"
                        if winners is None
                        else "eligible"
                        if alive
                        else "not_alive",
                    )
                events.append(item)
    return events
