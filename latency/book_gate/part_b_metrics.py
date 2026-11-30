"""Independent venue-clock replay of the two registered C-6(b) measures."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict, deque
from datetime import UTC, datetime
from decimal import Decimal
import re

from pmlab.stats import bootstrap_sum_ci
from .frames import venue_ms

# Integer price arithmetic makes all protocol boundaries (including equality) exact.
S = 10**12
CENT = S // 100
DELAYS = (250, 500, 1000, 2000, 5000, 10000, 30000, 60000, 120000, 300000)
LIVE_DELAYS = (1000, 2000, 5000, 10000, 30000)
BUDGETS = (20, 50, 200)
TAKER_DELAY_MS = (
    1000  # Both MLB and League of Legends; no NBA or crypto in this sample.
)


def price(value):
    if value is None:
        return None
    scaled = Decimal(str(value)) * S
    if not scaled.is_finite() or scaled != int(scaled) or not 0 <= scaled <= S:
        raise ValueError("invalid archive price")
    return int(scaled)


def levels(raw):
    if not isinstance(raw, list):
        raise ValueError("book lacks a side")
    result = {}
    for r in raw:
        p = price(r["price"])
        q = float(r["size"])
        if p is None or not 0 <= q < float("inf") or p in result:
            raise ValueError("invalid or repeated book level")
        if q:
            result[p] = q
    return result


def quote(row):
    b, a = price(row.get("best_bid")), price(row.get("best_ask"))
    return (b, a) if b is not None and a is not None and 0 < b < a < S else None


def near(q, width):
    return q is not None and q[1] - q[0] <= width * CENT


class Quotes:
    def __init__(self, entries):
        entries.sort(key=lambda x: (x[0], x[1], x[2]))
        self.ts = [r[0] for r in entries]
        self.q = [r[3] for r in entries]
        self.mid2 = [sum(q) if q is not None else None for q in self.q]
        self.bad = [0]
        for q in self.q:
            self.bad.append(self.bad[-1] + (q is None))

    def at(self, t):
        i = bisect_right(self.ts, t) - 1
        return self.q[i] if i >= 0 else None

    def histories(self, instants):
        """A monotone sliding range, including the carried state at its left endpoint."""
        low, high = deque(), deque()
        last = -1
        for t in instants:
            left = bisect_right(self.ts, t - 35000) - 1
            right = bisect_right(self.ts, t - 5000) - 1
            while last < right:
                last += 1
                v = self.mid2[last]
                if v is None:
                    continue
                while low and self.mid2[low[-1]] >= v:
                    low.pop()
                while high and self.mid2[high[-1]] <= v:
                    high.pop()
                low.append(last)
                high.append(last)
            while low and low[0] < left:
                low.popleft()
            while high and high[0] < left:
                high.popleft()
            if (
                left < 0
                or right < left
                or self.bad[right + 1] != self.bad[left]
                or not low
                or not near(self.q[right], 5)
                or not 10 * CENT <= self.mid2[right] <= 190 * CENT
                or self.mid2[high[0]] - self.mid2[low[0]] > 4 * CENT
            ):
                yield None
            else:
                yield self.mid2[right]


def events(quotes, trades, start):
    result = []
    last = None
    for i, (t, m0) in enumerate(zip(quotes.ts, quotes.histories(quotes.ts))):
        if (
            m0 is None
            or (last is not None and t - last < 60000)
            or not near(quotes.q[i], 10)
        ):
            continue
        move = quotes.mid2[i] - m0
        if abs(move) < 10 * CENT:
            continue
        direction = 1 if move > 0 else -1
        t0 = next(
            quotes.ts[j]
            for j in range(bisect_right(quotes.ts, t - 5000), i + 1)
            if quotes.mid2[j] is not None
            and direction * (quotes.mid2[j] - m0) >= 2 * CENT
        )
        last = t
        if start + 40000 <= t0 < start + 3000000:
            result.append((t0, t, m0, move, direction))
    triggers = []
    ts = [tr[0] for tr in trades]
    last = None
    for i, (tr, m0) in enumerate(zip(trades, quotes.histories(ts))):
        t, p = tr[:2]
        if (
            not start + 40000 <= t < start + 3000000
            or m0 is None
            or (last is not None and t - last < 60000)
        ):
            continue
        delta = 2 * p - m0
        if abs(delta) < 10 * CENT:
            continue
        direction = 1 if delta > 0 else -1
        earlier = trades[bisect_left(ts, t - 3000) : bisect_left(ts, t)]
        if any(direction * (2 * old[1] - m0) >= 10 * CENT for old in earlier):
            triggers.append((t, p, m0, direction))
            last = t
    return result, triggers


def timeline(rows, canonical, start, opening):
    bbos = []
    changes = []
    prints = []
    resolution = None
    if opening is not None:
        bbos.append((start, -2, -2, quote(opening)))
        if opening.get("bids") is not None and opening.get("asks") is not None:
            changes.append((start, -2, -2, "book", opening))
    for r in rows:
        kind = r["event_type"]
        t = venue_ms(r["timestamp"])
        order = r["row_ordinal"]
        seq = r.get("sequence") or 0
        if kind == "market_resolved":
            winner = r.get("winning_asset_id")
            value = None if winner is None else int(winner == canonical)
            if (
                resolution
                and value is not None
                and resolution[1] is not None
                and resolution[1] != value
            ):
                raise ValueError("conflicting resolutions")
            if resolution is None or t < resolution[0]:
                resolution = (t, value)
            continue
        native = r.get("asset_id") == canonical
        if kind == "last_trade_price" and r.get("asset_id") is not None:
            p = price(r["price"])
            side = r["side"]
            size = float(r["size"])
            if p is None or side not in ("BUY", "SELL") or not 0 < size < float("inf"):
                raise ValueError("invalid trade")
            prints.append(
                (
                    t,
                    p if native else S - p,
                    side if native else {"BUY": "SELL", "SELL": "BUY"}[side],
                    size,
                    order,
                    seq,
                )
            )
        elif native and kind == "best_bid_ask":
            bbos.append((t, order, seq, quote(r)))
        elif native and kind in ("book", "price_change"):
            effective = t + r["recv_lag_ms"] if kind == "book" else t
            # A later-arriving snapshot with an old venue clock never seeds an earlier query.
            changes.append((effective, order, seq, kind, r))
    prints.sort(key=lambda x: (x[0], x[4], x[5]))
    changes.sort(key=lambda x: (x[0], x[1], x[2], 0 if x[3] == "book" else 1))
    return Quotes(bbos), changes, prints, resolution


def snap_at(changes, instants, resolution):
    """Record only requested instants, never use a partial depth prior to the first snapshot."""
    out = {}
    i = 0
    book = None
    for t in sorted(instants):
        while i < len(changes) and changes[i][0] <= t:
            _, _, _, kind, r = changes[i]
            i += 1
            if kind == "book":
                book = (levels(r["bids"]), levels(r["asks"]))
            elif book is not None:
                side = r["side"]
                if side not in ("BUY", "SELL"):
                    raise ValueError("invalid change side")
                p, q = price(r["price"]), float(r["size"])
                if p is None or not 0 <= q < float("inf"):
                    raise ValueError("invalid size update")
                which = book[0 if side == "BUY" else 1]
                if q:
                    which[p] = q
                else:
                    which.pop(p, None)
        if resolution is not None and t >= resolution[0]:
            out[t] = ({}, {})
        else:
            out[t] = None if book is None else (book[0].copy(), book[1].copy())
    return out


def mark(quotes, resolution, t):
    if resolution and resolution[0] <= t:
        return None if resolution[1] is None else 2 * S * resolution[1]
    q = quotes.at(t)
    return sum(q) if near(q, 10) else None


def side_levels(book, direction):
    return book[1] if direction == 1 else book[0]


def stale(book, direction, ref, rate):
    if book is None:
        return None
    result = {}
    for p, q in side_levels(book, direction).items():
        gap = direction * (ref - 2 * p)
        if gap < 4 * CENT:
            continue
        x = p / S
        gain = gap / (2 * S) - rate * x * (1 - x)
        if gain > 0:
            result[p] = (q, x if direction == 1 else 1 - x, gain)
    return result


def walk(options, budget):
    spent = pnl = shares = 0.0
    for q, cost, gain in sorted(options, key=lambda x: x[1]):
        take = q if cost == 0 else min(q, (budget - spent) / cost)
        if take <= 0:
            break
        spent += take * cost
        pnl += take * gain
        shares += take
    return {"cost": spent, "pnl": pnl, "shares": shares}


def score_jump(event, ref, books, prints, fee):
    t, _, m0, move, side = event
    if ref is None:
        return {"status": "no_reference"}
    if 2 * side * (ref - m0) < abs(move):
        return {"status": "reverted", "ref": ref / (2 * S)}
    measured = {}
    for d in (0, *DELAYS):
        measured[d] = stale(books[t + d], side, ref, fee)
    standing = {}
    upper = {}
    for d, levels0 in measured.items():
        if levels0 is None:
            standing[str(d)] = None
            continue
        standing[str(d)] = dict(
            shares=sum(v[0] for v in levels0.values()),
            dollars=sum(v[0] * v[1] for v in levels0.values()),
            profit=sum(v[0] * v[2] for v in levels0.values()),
        )
    for d in DELAYS:
        depth = stale(books[t + d + TAKER_DELAY_MS], side, ref, fee)
        upper[str(d)] = (
            None
            if depth is None
            else {str(b): walk(depth.values(), b) for b in BUDGETS}
        )
    exits = {}
    for d in (1000, 5000, 60000):
        a, b = measured[0], measured[d]
        if a is None or b is None:
            exits[str(d)] = None
            continue
        volume = Counter()
        for ts, p, trade_side, q, *_ in prints:
            if ts > t + d:
                break
            if t < ts and trade_side == ("BUY" if side == 1 else "SELL") and p in a:
                volume[p] += q
        reduction = taken = 0.0
        for p, (q, *_) in a.items():
            loss = max(0.0, q - b.get(p, (0.0,))[0])
            reduction += loss
            taken += min(loss, volume[p])
        exits[str(d)] = dict(
            reduced=reduction, taken=taken, cancelled=reduction - taken
        )
    return dict(
        status="confirmed",
        ref=ref / (2 * S),
        standing=standing,
        upper=upper,
        exits=exits,
    )


def score_market(rows, *, canonical, start_ms, fee_rate, opening=None):
    """Two public research measures for a single complete selected market-hour."""
    fee = float(fee_rate)
    if not 0 <= fee <= 1:
        raise ValueError("invalid fee rate")
    if not isinstance(canonical, bytes) or len(canonical) != 32:
        raise ValueError("canonical token must be a 32-byte archive ID")
    if len({r["market"] for r in rows if r.get("market") is not None}) > 1:
        raise ValueError("mixed market-hour")
    tokens = {r["asset_id"] for r in rows if r.get("asset_id") is not None}
    if len(tokens | {canonical}) > 2:
        raise ValueError("more than two tokens in binary market")
    quotes, changes, prints, resolution = timeline(rows, canonical, start_ms, opening)
    jumps, signals = events(quotes, prints, start_ms)
    if resolution is not None:
        jumps = [j for j in jumps if j[0] < resolution[0]]
        signals = [tr for tr in signals if tr[0] < resolution[0]]
    instants = {t + d for t, *_ in jumps for d in (0, 5000, *DELAYS)}
    instants.update(t + d + TAKER_DELAY_MS for t, *_ in jumps for d in DELAYS)
    instants.update(t + d + TAKER_DELAY_MS for t, *_ in signals for d in LIVE_DELAYS)
    books = snap_at(changes, instants, resolution)
    jump_rows = []
    trigger_rows = []
    tradable_prints = (
        prints if not resolution else [r for r in prints if r[0] < resolution[0]]
    )
    for event in jumps:
        t, i, m0, move, direction = event
        checks = []
        for ts in (t, t + 5000):
            book = books[ts]
            expected = quotes.at(ts)
            checks.append(
                None
                if book is None or expected is None
                else bool(
                    book[0] and book[1] and (max(book[0]), min(book[1])) == expected
                )
            )
        jump_rows.append(
            dict(
                t=t,
                candidate=i,
                m0=m0 / (2 * S),
                move=move / (2 * S),
                direction=direction,
                checks=checks,
                primary=score_jump(
                    event,
                    mark(quotes, resolution, t + 600000),
                    books,
                    tradable_prints,
                    fee,
                ),
                exploratory_60s=score_jump(
                    event,
                    mark(quotes, resolution, t + 60000),
                    books,
                    tradable_prints,
                    fee,
                ),
            )
        )
    for t, p, m0, direction in signals:
        ref = mark(quotes, resolution, t + 600000)
        settled = (
            None
            if resolution is None or resolution[0] >= start_ms + 3600000
            else resolution[1]
        )
        amounts = {}
        for d in LIVE_DELAYS:
            book = books[t + d + TAKER_DELAY_MS]
            if book is None:
                amounts[str(d)] = None
                continue
            options = []
            for x, q in side_levels(book, direction).items():
                if direction * (x - p) > CENT:
                    continue
                cost = (x if direction == 1 else S - x) / S
                fee_per_share = fee * cost * (1 - cost)
                options.append((q, cost, fee_per_share))
            spends = {}
            for budget in (20, 50):
                fill = walk(options, budget)
                expenses = fill["cost"] + fill["pnl"]
                shares = fill["shares"]

                def pnl(value):
                    if not shares:
                        return 0.0
                    if value is None:
                        return None
                    return shares * (value if direction == 1 else 1 - value) - expenses

                spends[str(budget)] = {
                    "cost": fill["cost"],
                    "fee": fill["pnl"],
                    "shares": shares,
                    "pnl": pnl(ref / (2 * S) if ref is not None else None),
                    "settlement_pnl": pnl(settled),
                }
            amounts[str(d)] = spends
        trigger_rows.append(
            dict(
                t=t,
                price=p / S,
                m0=m0 / (2 * S),
                direction=direction,
                mark=None if ref is None else ref / (2 * S),
                fill=amounts,
            )
        )
    return dict(
        start_ms=start_ms,
        coverage_seconds=2960,
        trades=len(prints),
        bbo_rows=len(quotes.ts) - int(opening is not None),
        opening_bbo=bool(opening is not None and quote(opening) is not None),
        bbo_gap_over_10s=sum(b - a > 10000 for a, b in zip(quotes.ts, quotes.ts[1:])),
        bbo_gap_over_60s=sum(b - a > 60000 for a, b in zip(quotes.ts, quotes.ts[1:])),
        repricings=jump_rows,
        triggers=trigger_rows,
    )


def clusters(entries):
    """Transitive closure for same event within 60 s or same category within 1 s."""
    entries = sorted(entries, key=lambda r: (r["t"], r["key"], str(r["cid"])))
    links = list(range(len(entries)))

    def root(i):
        while links[i] != i:
            links[i] = links[links[i]]
            i = links[i]
        return i

    by_event = {}
    by_category = {}
    for i, r in enumerate(entries):
        for seen, group, lag in (
            (by_event, r["key"], 60000),
            (by_category, r["category"], 1000),
        ):
            prev = seen.get(group)
            if prev is not None and r["t"] - entries[prev]["t"] <= lag:
                links[root(i)] = root(prev)
            seen[group] = i
    return [dict(r, cluster=root(i)) for i, r in enumerate(entries)]


def lower_key(row):
    if row.get("event_slug"):
        return row["event_slug"]
    slug = row.get("slug") or ""
    dated = re.match(r"^(.+?-\d{4}-\d{2}-\d{2})(?:-|$)", slug)
    return dated.group(1) if dated else slug or row["cid"]


def finite_band(values, per_week, seed):
    if not values:
        return None
    low, high = bootstrap_sum_ci(values, n_boot=2000, seed=seed)
    return [low * per_week, high * per_week]


def period_report(markets, hours, seed):
    exposure = len(set(hours)) * 2960
    factor = 604800 / exposure if exposure else None
    jumps = []
    signals = []
    for market in markets:
        key = lower_key(market)
        base = {
            "cid": market["cid"],
            "category": market.get("category") or market["family"],
            "key": key,
        }
        jumps.extend({**base, **r} for r in market["repricings"])
        signals.extend({**base, **r} for r in market["triggers"])
    jumps = clusters(jumps)
    signals = clusters(signals)
    weekly = lambda total: total * factor if factor is not None else None
    output = dict(
        hours=len(set(hours)),
        exposure_seconds=exposure,
        market_hours=len(markets),
        distinct_markets=len({r["cid"] for r in markets}),
        repricings=len(jumps),
        repricing_clusters=len({r["cluster"] for r in jumps}),
        repricings_per_week=weekly(len(jumps)),
        triggers=len(signals),
        trigger_clusters=len({r["cluster"] for r in signals}),
        checks_both_match=sum(r["checks"] == [True, True] for r in jumps),
    )
    for name in ("primary", "exploratory_60s"):
        valid = [r for r in jumps if r[name]["status"] == "confirmed"]
        counts = Counter(r[name]["status"] for r in jumps)
        upper = {}
        for d in DELAYS:
            entries = {}
            for b in BUDGETS:
                per = defaultdict(float)
                missing = 0
                for r in valid:
                    fill = r[name]["upper"][str(d)]
                    if fill is None:
                        missing += 1
                        continue
                    per[r["cluster"]] += fill[str(b)]["pnl"]
                total = sum(per.values())
                entries[str(b)] = dict(
                    profit=total,
                    per_week=weekly(total),
                    measured=len(valid) - missing,
                    missing=missing,
                    clusters_with_depth=len(per),
                    contributing_clusters=sum(value > 0 for value in per.values()),
                    largest_positive_cluster_share=max(per.values()) / total
                    if total > 0
                    else None,
                )
            upper[str(d)] = entries
        standing = {}
        for d in (0, *DELAYS):
            seen = [
                r[name]["standing"][str(d)]
                for r in valid
                if r[name]["standing"][str(d)] is not None
            ]
            sumrow = {
                k: sum(row[k] for row in seen) for k in ("dollars", "profit", "shares")
            }
            standing[str(d)] = {
                **sumrow,
                "profit_per_week": weekly(sumrow["profit"]),
                "measured": len(seen),
                "missing": len(valid) - len(seen),
            }
        gone = {}
        for d in (1000, 2000):
            pairs = [
                (r[name]["standing"]["0"], r[name]["standing"][str(d)]) for r in valid
            ]
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            z = sum(a["profit"] for a, b in pairs)
            gone[str(d)] = dict(
                share=1 - sum(b["profit"] for a, b in pairs) / z if z > 0 else None,
                matched_events=len(pairs),
                missing=len(valid) - len(pairs),
            )
        exits = {}
        for d in (1000, 5000, 60000):
            known = [
                r[name]["exits"][str(d)]
                for r in valid
                if r[name]["exits"][str(d)] is not None
            ]
            exits[str(d)] = {
                **{
                    k: sum(row[k] for row in known)
                    for k in ("reduced", "taken", "cancelled")
                },
                "measured": len(known),
                "missing": len(valid) - len(known),
            }
        output[name] = dict(
            statuses={k: counts[k] for k in ("confirmed", "reverted", "no_reference")},
            confirmed_clusters=len({r["cluster"] for r in valid}),
            standing=standing,
            share_gone=gone,
            upper=upper,
            exits=exits,
        )
    realtime = {}
    for d in LIVE_DELAYS:
        group = {}
        for b in (20, 50):
            per = defaultdict(float)
            missing_depth = missing_mark = settled = 0
            spend = fees = settlement_total = 0.0
            for r in signals:
                fill = r["fill"][str(d)]
                if fill is None:
                    missing_depth += 1
                    continue
                x = fill[str(b)]
                spend += x["cost"]
                fees += x["fee"]
                if x["settlement_pnl"] is not None:
                    settlement_total += x["settlement_pnl"]
                    settled += 1
                if x["pnl"] is None:
                    missing_mark += 1
                    continue
                per[r["cluster"]] += x["pnl"]
            total = sum(per.values())
            group[str(b)] = dict(
                profit=total,
                per_week=weekly(total),
                spent=spend,
                fees=fees,
                measured=len(signals) - missing_depth - missing_mark,
                missing_depth=missing_depth,
                missing_mark=missing_mark,
                settlement_measured=settled,
                settlement_profit=settlement_total,
                clusters=len(per),
                ci95_per_week=finite_band(list(per.values()), factor, seed)
                if factor
                else None,
            )
        realtime[str(d)] = group
    output["real_time"] = realtime
    return output


def summarize(markets, *, hours_by_family=None, seed=7):
    """Scale to observed selected hours. The season dates differ from the original 20–29 Nov sample."""
    by = defaultdict(list)
    for row in markets:
        by[row["family"]].append(row)
    if hours_by_family is None:
        hours_by_family = {
            f: sorted({m["start_ms"] for m in rows}) for f, rows in by.items()
        }

    def stamp(d):
        return int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp() * 1000)

    start = stamp("2026-10-01")
    end_by = {"lol": stamp("2026-11-11"), "mlb": stamp("2026-11-01")}
    output = {}
    for fam, hours in hours_by_family.items():
        hours = set(hours)
        rows = by[fam]
        if any(m["start_ms"] not in hours for m in rows):
            raise ValueError("market-hour outside observed exposure")
        if len({(m["cid"], m["start_ms"]) for m in rows}) != len(rows):
            raise ValueError("repeated market-hour")
        if fam not in end_by:
            raise ValueError("unknown seasonal family")
        end = end_by[fam]
        if any(not start <= h < end for h in hours):
            raise ValueError("hour outside the family season")
        middle = (start + end) // 2
        parts = {}
        for label, selected in (
            ("all", hours),
            ("season_early", {h for h in hours if h < middle}),
            ("season_late", {h for h in hours if h >= middle}),
        ):
            parts[label] = period_report(
                [m for m in rows if m["start_ms"] in selected], selected, seed
            )
        early, late = parts["season_early"], parts["season_late"]
        halves = [part["primary"]["upper"]["5000"]["50"] for part in (early, late)]
        slow = all(
            h["per_week"] is not None
            and h["per_week"] >= 20
            and h["contributing_clusters"] >= 10
            and h["missing"] == 0
            and h["largest_positive_cluster_share"] is not None
            and h["largest_positive_cluster_share"] <= 0.5
            for h in halves
        )
        positive = []
        for d in LIVE_DELAYS:
            x = late["real_time"][str(d)]["50"]
            if (
                d >= 2000
                and x["measured"] >= 30
                and not x["missing_depth"]
                and not x["missing_mark"]
                and x["ci95_per_week"]
                and x["ci95_per_week"][0] > 0
            ):
                positive.append(d)
        output[fam] = dict(
            selected_sample_slow_thresholds_met=slow,
            selected_sample_positive_late_delays_ms=positive,
            selected_sample_qualified=bool(slow and positive),
            season_start_ms=start,
            season_midpoint_ms=middle,
            season_end_exclusive_ms=end,
            inference="descriptive; selected eight highest-turnover hours",
            **parts,
        )
    return output
