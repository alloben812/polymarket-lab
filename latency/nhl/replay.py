"""Independent receive-clock replay of the frozen NHL paper protocol (plan 5.5)."""

import argparse
from collections import Counter, defaultdict, deque
from datetime import UTC, date, datetime, timedelta
import gzip
from heapq import heappop, heappush
from itertools import groupby
import json
from math import isfinite
import os
import subprocess
from pathlib import Path
import time

from pmlab.fees import fee_per_share
from pmlab.stats import bootstrap_sum_ci
from latency.clock_quality import ClockSeries

DATA = Path(__file__).resolve().parents[1] / "data" / "nhl"
S = 1_000_000_000
EPS = 1e-10
DELAYS = (1, 2, 5, 10, 30)
BUDGETS = (20, 50)
DECISION = "5/50"


def cell_key(delay, budget):
    return f"{delay}/{budget}"


def spread_ok(quote, maximum):
    return quote is not None and quote[1] - quote[0] <= maximum + EPS


def mid(quote):
    return (quote[0] + quote[1]) / 2


class Book:
    def __init__(self):
        self.sides = {"BUY": {}, "SELL": {}}
        self.synced = False

    def replace(self, event):
        self.sides = {
            side: {
                float(x["price"]): float(x["size"])
                for x in event[name]
                if float(x["size"]) > 0
            }
            for side, name in (("BUY", "bids"), ("SELL", "asks"))
        }
        self.synced = True

    def change(self, updates):
        if not self.synced:
            return
        for item in updates:
            side = self.sides[item["side"]]
            p, size = float(item["price"]), float(item["size"])
            if size > 0:
                side[p] = size
            else:
                side.pop(p, None)

    def quote(self):
        bids, asks = self.sides["BUY"], self.sides["SELL"]
        if self.synced and bids and asks:
            bid, ask = max(bids), min(asks)
            if 0 < bid < ask < 1:
                return bid, ask
        return None

    def levels(self, direction, buy):
        # A buy on the other outcome crosses the canonical bids at (1 - bid).
        side = "SELL" if (direction == 1) == buy else "BUY"
        levels = [
            (price if direction == 1 else 1 - price, size)
            for price, size in self.sides[side].items()
            if 0 < price < 1
        ]
        return sorted(levels, reverse=not buy)


def fill_entry(levels, budget, limit, rate):
    qty = cost = fee = 0.0
    for price, visible in levels:
        if price > limit + EPS or budget - cost <= EPS:
            break
        take = min(visible, (budget - cost) / price)
        qty += take
        cost += take * price
        fee += take * fee_per_share(price, rate)
    return qty, cost, fee


def fill_exit(levels, qty, rate):
    sold = proceeds = 0.0
    for price, visible in levels:
        take = min(visible, qty - sold)
        sold += take
        proceeds += take * (price - fee_per_share(price, rate))
        if qty - sold <= EPS:
            break
    return sold, proceeds


class Signals:
    def __init__(self):
        self.quotes = deque()
        self.last_signal = -60 * S

    def update(self, now, quote):
        quotes = self.quotes
        # Keep the state in force at the beginning of the quiet interval.
        while len(quotes) > 1 and quotes[1][0] <= now - 35 * S:
            quotes.popleft()
        if not quotes or quotes[-1][1] != quote:
            quotes.append((now, quote))
        if (
            not spread_ok(quote, 0.10)
            or quotes[0][0] > now - 35 * S
            or now - self.last_signal < 60 * S
        ):
            return None
        before = [(t, q) for t, q in quotes if t <= now - 5 * S]
        if not before or any(q is None for _, q in before):
            return None
        previous = before[-1][1]
        m0 = mid(previous)
        delta = mid(quote) - m0
        if (
            not spread_ok(previous, 0.05)
            or not 0.05 - EPS <= m0 <= 0.95 + EPS
            or abs(delta) < 0.05 - EPS
        ):
            return None
        mids = [mid(q) for _, q in before]
        if max(mids) - min(mids) > 0.02 + EPS:
            return None
        direction = 1 if delta > 0 else -1
        t0 = next(
            t
            for t, q in quotes
            if t > now - 5 * S
            and q is not None
            and direction * (mid(q) - m0) >= 0.01 - EPS
        )
        self.last_signal = now
        return t0, direction


def new_cell():
    return {
        "shares": None,
        "cost": None,
        "fee": None,
        "entry": "pending",
        "net_mid": None,
        "net_exit": None,
        "net_hold": None,
        "assumed_full_mid": None,
        "exit_sold": 0.0,
        "exit_proceeds": 0.0,
        "realizations": [],
    }


class Replay:
    def __init__(self, meta):
        self.meta = meta
        ordering = meta["tokens"]
        self.tokens = tuple(
            str(x)
            for x in (ordering.values() if isinstance(ordering, dict) else ordering)
        )
        if len(self.tokens) != 2 or len(set(self.tokens)) != 2:
            raise ValueError("expected two distinct NHL assets")
        self.token = self.tokens[0]
        self.delay = round(
            float(1 if meta.get("delay_s") is None else meta["delay_s"]) * S
        )
        self.rate = float(0.05 if meta.get("fee_rate") is None else meta["fee_rate"])
        if not isfinite(self.rate) or not 0 <= self.rate <= 1 or self.delay < 0:
            raise ValueError("invalid NHL fee or delay")
        self.book = Book()
        self.signal = Signals()
        self.events = []
        self.pending = []
        self.winner = None
        self.resolution = None
        self.gaps = 0
        self.bbo_rows = self.bbo_matches = 0
        self.last_bbo = None
        self.lag_ms = Counter()
        self.first = self.last = None

    def invalidate(self):
        self.book = Book()
        self.signal.quotes.clear()
        self.last_bbo = None

    def resolve(self, asset, now):
        if str(asset) not in self.tokens:
            raise ValueError("resolution winner outside market")
        winner = str(asset) == self.token
        if self.winner is not None and winner != self.winner:
            raise ValueError("conflicting NHL resolutions")
        if self.winner is not None:
            return
        self.winner, self.resolution = winner, now
        for ev in self.events:
            for fade, cells in ((False, ev["cells"]), (True, ev["fade"])):
                for c in cells.values():
                    if c["entry"] == "filled":
                        self.settle(c, ev["direction"] * (-1 if fade else 1), now)

    def settle(self, c, direction, now):
        value = int(self.winner if direction == 1 else not self.winner)
        shares, basis = c["shares"], c["cost"] + c["fee"]
        c["net_hold"] = value * shares - basis
        if c.get("exit") == "gap":
            return
        left = shares - c["exit_sold"]
        if left > EPS:
            realized = left * (value - basis / shares)
            c["realizations"].append((now, realized))
        c["net_exit"] = c["exit_proceeds"] + left * value - basis
        c["exit"] = "settled"

    def frame(self, ev, now):
        kind = ev.get("event_type")
        token = str(ev.get("asset_id", ""))
        condition = self.meta.get("condition_id")
        venue_market = ev.get("market") or ev.get("condition_id")
        if condition and venue_market and condition != venue_market:
            return
        if not (condition and venue_market == condition) and token not in self.tokens:
            # Some per-market deltas identify only their assets. Enhanced subscriptions
            # also receive unrelated new-market broadcasts on the very same socket.
            if kind == "price_change":
                if not any(
                    str(x["asset_id"]) in self.tokens for x in ev["price_changes"]
                ):
                    return
            elif (
                kind != "market_resolved"
                or str(ev.get("winning_asset_id")) not in self.tokens
            ):
                return
        stamp = ev.get("timestamp")
        if stamp is not None:
            lag = (now // 1_000_000) - int(stamp)
            self.lag_ms[lag] += 1
        if kind == "market_resolved":
            winner = ev.get("winning_asset_id")
            if str(winner) in self.tokens:
                self.resolve(winner, now)
            return
        if self.winner is not None:
            return
        if kind == "book" and token == self.token:
            self.book.replace(ev)
        elif kind == "price_change":
            changes = [
                x for x in ev["price_changes"] if str(x["asset_id"]) == self.token
            ]
            if not changes:
                return
            self.book.change(changes)
        elif kind == "best_bid_ask" and token == self.token:
            top = float(ev["best_bid"]), float(ev["best_ask"])
            matches = self.book.quote() == top
            self.bbo_rows += 1
            self.bbo_matches += matches
            self.last_bbo = (stamp, top)
            # Quality check only: the subsequent BBO never enters the simulated order.
            if self.events:
                event = self.events[-1]
                if stamp is not None and event["exchange_ms"] == stamp:
                    event["bbo_match"] = top == tuple(event["quote"])
            return
        else:
            return
        quote = self.book.quote()
        trigger = self.signal.update(now, quote)
        if trigger is None:
            return
        t0, direction = trigger
        checked = None
        if stamp is not None and self.last_bbo and self.last_bbo[0] == stamp:
            checked = self.last_bbo[1] == quote
        event = {
            "det_ns": now,
            "t0_ns": t0,
            "direction": direction,
            "quote": quote,
            "primary": 40 * S <= t0 % (3600 * S) < 3000 * S,
            "exchange_ms": stamp,
            "bbo_match": checked,
            "cells": {},
            "fade": {},
        }
        self.events.append(event)
        i = len(self.events) - 1
        for d in DELAYS:
            for budget in BUDGETS:
                key = cell_key(d, budget)
                event["cells"][key], event["fade"][key] = new_cell(), new_cell()
            heappush(self.pending, (now + d * S + self.delay, i, "entry", d))
        heappush(self.pending, (now + 600 * S, i, "mid", 0))
        heappush(self.pending, (now + 600 * S + self.delay, i, "sell", 0))

    def advance(self, end):
        while self.pending and self.pending[0][0] <= end:
            now, index, action, delay = heappop(self.pending)
            ev = self.events[index]
            for sign, cells in ((1, ev["cells"]), (-1, ev["fade"])):
                direction = sign * ev["direction"]
                bid, ask = ev["quote"]
                limit = min(1.0, (ask if direction == 1 else 1 - bid) + 0.01)
                if action == "entry":
                    levels = (
                        self.book.levels(direction, True) if self.book.synced else []
                    )
                    for budget in BUDGETS:
                        c = cells[cell_key(delay, budget)]
                        c["entry_ns"] = now
                        if self.winner is not None:
                            c["entry"] = "resolved"
                            continue
                        if not self.book.synced:
                            c["entry"] = "gap"
                            continue
                        qty, cost, fee = fill_entry(levels, budget, limit, self.rate)
                        c.update(
                            shares=qty,
                            cost=cost,
                            fee=fee,
                            entry="filled" if qty else "empty",
                        )
                elif action == "mid":
                    top = self.book.quote()
                    mark = (
                        int(self.winner)
                        if self.winner is not None
                        else mid(top)
                        if top
                        else None
                    )
                    if mark is None:
                        continue
                    p = mark if direction == 1 else 1 - mark
                    for key, c in cells.items():
                        if c["entry"] in {"empty", "filled"}:
                            # Counterfactual only: same known limit, full notional, no size test.
                            budget = int(key.split("/")[1])
                            c["assumed_full_mid"] = (budget / limit) * (
                                p - limit - fee_per_share(limit, self.rate)
                            )
                        if c["entry"] == "filled":
                            c["net_mid"] = c["shares"] * p - c["cost"] - c["fee"]
                elif self.winner is None:
                    levels = self.book.levels(direction, False)
                    for c in cells.values():
                        if c["entry"] != "filled":
                            continue
                        if not self.book.synced:
                            c["exit"] = "gap"
                            continue
                        sold, net = fill_exit(levels, c["shares"], self.rate)
                        basis = c["cost"] + c["fee"]
                        c.update(exit="book", exit_sold=sold, exit_proceeds=net)
                        realized = net - sold * basis / c["shares"]
                        c["realizations"].append((now, realized))
                        if c["shares"] - sold <= EPS:
                            c["net_exit"] = net - basis

    def read_at(self, now, rows):
        if self.last is not None and now < self.last:
            raise ValueError("nonmonotonic receive time: coverage needs review")
        if self.first is None:
            self.first = now
        rows = list(rows)
        for row in rows:
            if row["kind"] == "gap":
                start = int(row.get("since_ns", self.last or now))
                # The prior row establishes coverage up to its receipt. Any ambiguity
                # before that receipt needs separate clock/gap review.
                if self.book.synced and self.last is not None and start < self.last:
                    raise ValueError(
                        "retroactive gap overlaps previously replayed rows"
                    )
                self.advance(min(start, now - 1))
                self.invalidate()
                self.gaps += 1
        self.advance(now - 1)
        for row in rows:
            kind = row["kind"]
            if kind == "connect":
                self.invalidate()
            elif kind == "resolution":
                self.resolve(row["winning_asset_id"], now)
            elif kind == "frame":
                payload = row["payload"]
                for ev in payload if isinstance(payload, list) else [payload]:
                    self.frame(ev, now)
        self.advance(now)
        self.last = now

    def result(self):
        # A market resolving early has a known mid valuation even beyond the last frame.
        if self.resolution is not None:
            self.advance(self.resolution + 601 * S + self.delay)
        return {
            "market_id": str(self.meta["market_id"]),
            "game_id": str(self.meta["game_id"]),
            "start_ms": self.meta["start_ms"],
            "qualifying": self.meta["qualifying"],
            "first_ns": self.first,
            "last_ns": self.last,
            "resolution_ns": self.resolution,
            "gaps": self.gaps,
            "bbo_rows": self.bbo_rows,
            "bbo_matches": self.bbo_matches,
            "lag_ms": sorted(self.lag_ms.items()),
            "events": self.events,
        }


def replay_game(meta, rows):
    runner = Replay(meta)
    for now, group in groupby(rows, key=lambda row: int(row["received_ns"])):
        runner.read_at(now, group)
    return runner.result()


def risk_timeline(games, through_ns=None):
    """Apply stage stops in receipt order across overlapping games; finish open positions."""
    timeline = []
    for g in games:
        game, market = g["game_id"], g["market_id"]
        if g["resolution_ns"] is not None:
            timeline.append((g["resolution_ns"], 2, market, -1, "game", game))
        for i, e in enumerate(g["events"]):
            if not e["primary"]:
                continue
            c = e["cells"][DECISION]
            if c["entry"] == "filled":
                timeline.append((c["entry_ns"], 1, market, i, "fill", game))
                for at, amount in c["realizations"]:
                    timeline.append((at, 0, market, i, "cash", amount))

    accepted, completed = set(), set()
    stop = None
    realized = 0.0
    for at, _, market, i, typ, value in sorted(timeline):
        if through_ns is not None and at > through_ns:
            break
        key = market, i
        if typ == "cash" and key in accepted:
            realized += value
        elif typ == "game" and stop is None:
            completed.add(value)
        elif typ == "fill" and stop is None:
            accepted.add(key)
        if stop is None:
            if len(accepted) >= 150:
                stop = at, "150 исполнений"
            elif realized <= -150 + EPS:
                stop = at, "бумажный убыток 150 USD"
            elif len(completed) >= 40:
                stop = at, "40 завершённых игр"
    return (
        {
            "filled": len(accepted),
            "net_usd": realized,
            "games": len(completed),
            "stop": bool(stop),
            "stop_ns": stop[0] if stop else None,
            "through_ns": through_ns,
            "stop_reason": stop[1] if stop else None,
        },
        accepted,
    )


def valuation(cells):
    counts = Counter(c["entry"] for c in cells)
    report = {
        "events": len(cells),
        "filled": counts["filled"],
        "empty": counts["empty"],
        "unknown_entry": counts["gap"],
        "entry_pending": counts["pending"],
        "resolved_before_entry": counts["resolved"],
    }
    for name in ("net_exit", "net_mid", "net_hold"):
        known = [c[name] for c in cells if c[name] is not None]
        report[name] = {"total_usd": sum(known), "valued": len(known)}
    return report


def latency_stats(games):
    histogram = Counter()
    for g in games:
        histogram.update(dict(g["lag_ms"]))
    total = sum(histogram.values())
    quantiles = {}
    for key, q in (("p50_ms", 0.5), ("p95_ms", 0.95), ("p99_ms", 0.99)):
        upto = 0
        quantiles[key] = None
        for ms, count in sorted(histogram.items()):
            upto += count
            if upto >= q * total:
                quantiles[key] = ms
                break
    return {"samples": total, **quantiles}


def stage_report(games, day=None, clock=None):
    eligible = [g for g in games if g["qualifying"]]
    # A fast game cannot trigger a permanent stop while an overlapping game still
    # has an unsealed minute whose cash flows might change that same instant.
    active = [g["watermark_ns"] for g in eligible if g.get("watermark_ns") is not None]
    through_ns = min(active, default=None)
    risk, admitted = risk_timeline(eligible, through_ns)

    stop_ns = risk["stop_ns"]
    games = [
        g
        for g in eligible
        if g["first_ns"] is not None
        and (stop_ns is None or g["first_ns"] <= stop_ns)
        and (
            day is None
            or datetime.fromtimestamp(g["start_ms"] / 1000, UTC).date().isoformat()
            == day
        )
    ]
    rows, all_rows = [], []
    for g in games:
        for i, e in enumerate(g["events"]):
            if stop_ns is not None and e["det_ns"] >= stop_ns:
                continue
            if (
                e["primary"]
                and e["cells"][DECISION]["entry"] == "filled"
                and (g["market_id"], i) not in admitted
            ):
                continue
            if (
                stop_ns is not None
                and e["cells"][DECISION].get("entry_ns", e["det_ns"]) > stop_ns
            ):
                continue
            all_rows.append((g["game_id"], e))
            if e["primary"]:
                rows.append((g["game_id"], e))
    groups = defaultdict(list)
    for g in games:
        groups[g["game_id"]]
    for gid, e in rows:
        groups[gid].append(e["cells"][DECISION])
    per_game = {gid: valuation(cs) for gid, cs in groups.items()}
    recorded = {g["game_id"] for g in games}
    finished = {g["game_id"] for g in games if g["resolution_ns"] is not None}
    bbo_matched = sum(e["bbo_match"] is True for _, e in rows)
    bbo_checked = sum(e["bbo_match"] is not None for _, e in rows)
    bbo_rate = bbo_matched / len(rows) if rows else None
    book_assessment = {
        "signals": len(rows),
        "compared": bbo_checked,
        "matched": bbo_matched,
        "share_of_signals_matched": bbo_rate,
        "quote_updates_compared": sum(g["bbo_rows"] for g in games),
        "quote_updates_matched": sum(g["bbo_matches"] for g in games),
    }
    cells = {}
    for group, group_rows, key in (
        ("primary", rows, "cells"),
        ("all_times", all_rows, "cells"),
        ("fade_primary", rows, "fade"),
    ):
        cells[group] = {
            cell_key(d, b): valuation([e[key][cell_key(d, b)] for _, e in group_rows])
            for d in DELAYS
            for b in BUDGETS
        }
    main = cells["primary"][DECISION]
    timing = None
    if clock is not None:
        resolutions = {g["game_id"]: g["resolution_ns"] for g in games}
        clean = []
        counts = Counter()
        for gid, event in rows:
            cell = event["cells"][DECISION]
            if cell["entry"] != "filled":
                continue
            # The entry and book exit share the same market delay: 600 minus 5 seconds.
            end_ns = cell["entry_ns"] + 595 * S
            if resolutions[gid] is not None:
                end_ns = min(end_ns, resolutions[gid])
            grade = clock.classify(
                event["det_ns"] // 1_000_000, (end_ns + 999_999) // 1_000_000
            )
            counts[grade] += 1
            if grade == "within":
                clean.append(cell)
        timing = dict(
            within=counts["within"],
            over=counts["over"],
            unknown=counts["unknown"],
            clean_exit=valuation(clean)["net_exit"],
        )
    by_start = sorted(
        recorded,
        key=lambda gid: (min(g["start_ms"] for g in games if g["game_id"] == gid), gid),
    )
    totals = [per_game[gid]["net_exit"]["total_usd"] for gid in by_start]
    net = sum(totals)
    best_share = max(totals) / net if net > EPS and totals else None
    halves = [sum(totals[: len(totals) // 2]), sum(totals[len(totals) // 2 :])]
    lower, upper = bootstrap_sum_ci(totals, n_boot=2000) if totals else (None, None)
    excluding = sum(sorted(totals, reverse=True)[3:])
    games_with_fills = sum(st["filled"] > 0 for st in per_game.values())
    size = main["filled"] >= 150 and games_with_fills >= 40
    quality = bool(
        bbo_rate is not None
        and bbo_rate >= 0.97
        and main["unknown_entry"] == 0
        and main["entry_pending"] == 0
        and main["net_exit"]["valued"] == main["filled"]
        and finished == recorded
    )
    verdict = "INCONCLUSIVE"
    if size and quality:
        if net <= 0:
            verdict = "FAIL"
        elif lower > 0 and min(halves) > 0 and best_share <= 0.25 and excluding > 0:
            verdict = "PASS"

    def side_price(e):
        bid, ask = e["quote"]
        return ask if e["direction"] == 1 else 1 - bid

    splits = {
        "up": [e for _, e in rows if e["direction"] == 1],
        "down": [e for _, e in rows if e["direction"] == -1],
        "up_to_0.50": [e for _, e in rows if side_price(e) <= 0.5],
        "above_0.50": [e for _, e in rows if side_price(e) > 0.5],
    }
    assumed = {}
    for group in ("filled", "empty"):
        values = []
        for _, event in rows:
            cell = event["cells"][DECISION]
            if cell["entry"] == group and cell["assumed_full_mid"] is not None:
                values.append(cell["assumed_full_mid"])
        assumed[group] = {"priced": len(values), "total_usd": sum(values)}
    return {
        "risk": risk,
        "day_utc": day,
        "games_recorded": len(recorded),
        "games_finished": len(finished),
        "games_with_fills": games_with_fills,
        "decision": main,
        "clock_quality": timing,
        "cells": cells,
        "per_game": per_game,
        "best_game_share": best_share,
        "halves_usd": halves,
        "bootstrap_95_usd": [lower, upper],
        "without_best_three_usd": excluding,
        "assumed_full_mid_at_entry_limit": assumed,
        "splits": {
            k: valuation([e["cells"][DECISION] for e in v]) for k, v in splits.items()
        },
        "bbo": book_assessment,
        "receive_minus_venue": latency_stats(games),
        "verdict": verdict,
        "gaps": sum(g["gaps"] for g in games),
    }


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temp.write_text(text)
    temp.replace(path)


def atomic_json(path, value):
    atomic(
        path,
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
    )


def read_segment(path):
    with gzip.open(path, "rt") as stream:
        for line in stream:
            yield json.loads(line)


class Scorer:
    """Read each closed gzip member once per process. Settlement closes the last one."""

    def __init__(self, data):
        self.data = data
        self.running = {}

    def collect(self):
        out, errors = [], {}
        for path in sorted((self.data / "games").glob("*/market.json")):
            meta = json.loads(path.read_text())
            if not meta["qualifying"]:
                continue
            folder = path.parent
            k = meta["market_id"]
            if k not in self.running:
                self.running[k] = (Replay(meta), set())
            runner, processed = self.running[k]
            segments = sorted((folder / "tape").glob("*.jsonl.gz"))
            closed = (folder / "resolution.json").exists()
            # The active last member can have a flushed JSON line without a gzip footer.
            # A legitimately still-open book can only drive deadlines to the last received row.
            to_read = segments if closed else segments[:-1]
            try:
                for segment in to_read:
                    if segment.name in processed:
                        continue
                    for ts, group in groupby(
                        read_segment(segment), key=lambda r: r["received_ns"]
                    ):
                        runner.read_at(ts, group)
                    processed.add(segment.name)
            except (OSError, EOFError, ValueError, KeyError, TypeError) as exc:
                self.running.pop(k)
                errors[k] = f"{type(exc).__name__}: {exc}"
                continue
            result = runner.result()
            if not closed and segments:
                result["watermark_ns"] = (
                    runner.last
                    if runner.last is not None
                    else int(segments[0].name.split(".")[0])
                )
            out.append(result)
        return out, errors

    def update(self, publish=False):
        games, errors = self.collect()
        report = stage_report(games)
        now = int(time.time() * 1000)
        report["checked_ms"], report["read_errors"] = now, errors
        if errors:
            report["verdict"] = "INCONCLUSIVE"
        risk = dict(report["risk"], checked_ms=now, read_errors=errors)
        prior_path = self.data / "decision.json"
        prior = json.loads(prior_path.read_text()) if prior_path.exists() else {}
        if prior.get("stop"):
            risk.update(
                {k: prior[k] for k in ("stop", "stop_ns", "stop_reason") if k in prior}
            )
        if errors:
            # An unreadable market makes the joint stop time unknowable. Keep the last
            # certified counts; the raw recorder can continue observing for repair.
            risk = {
                **(prior or risk),
                "checked_ms": now,
                "read_errors": errors,
                "requires_review": True,
            }
        atomic_json(prior_path, risk)
        atomic_json(self.data / "report.json", report)
        if publish:
            # Publish at noon UTC the day after game start; catch up one missed
            # daily report per tick after a restart. This includes late-night games.
            utc_now = datetime.fromtimestamp(now / 1000, UTC)
            last_day = utc_now.date() - timedelta(days=1 if utc_now.hour >= 12 else 2)
            if risk.get("stop_ns"):
                final = datetime.fromtimestamp(risk["stop_ns"] / S, UTC).date()
                last_day = min(last_day, final)
            due = date(2026, 12, 1)
            while (
                due <= last_day and (self.data / "published" / due.isoformat()).exists()
            ):
                due += timedelta(days=1)
            if due <= last_day:
                day = due.isoformat()
                daily = stage_report(games, day, clock_for_day(day))
                daily["read_errors"] = errors
                publish_daily(self.data, day, daily)
        return report


def clock_for_day(day):
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)
    return ClockSeries.read(start, start + 2 * 86_400_000)


def daily_text(day, result):
    decision = result["decision"]

    def dollars(name):
        v = decision[name]
        return (
            f"{v['total_usd']:+.2f} ({v['valued']}/{decision['filled']})"
            if v["valued"]
            else "— (0)"
        )

    def fmt(v):
        return "—" if v is None else str(v)

    share = result["best_game_share"]
    lag = result["receive_minus_venue"]
    timing = result.get("clock_quality")
    sensitivity = ""
    if timing is not None:
        clean = timing["clean_exit"]
        sensitivity = (
            f"Исполнения по границе времени Mac: до 20 мс — {timing['within']}, "
            f"превышение — {timing['over']}, без достаточного измерения — {timing['unknown']}. "
            f"По {clean['valued']} оценённым исполнениям с подтверждёнными часами "
            f"сумма после выхода — {clean['total_usd']:+.2f} USD.\n"
        )
    return (
        f"от: Codex · кому: Claude · нужно: к сведению\n\n"
        f"Пункт 5.5. Бумажная запись НХЛ по дате начала матча в UTC, {day}. "
        f"Задержка 5 с плюс задержка рынка, бюджет 50 USD. Сумма после обеих комиссий. "
        f"В скобках указано число оценённых исполнений.\n\n"
        "| Игр начато / завершено | Сигналов | Бумажных исполнений | Выход в стакан, USD | Середина через 10 мин, USD | До расчёта, USD |\n"
        "|---|---|---|---|---|---|\n"
        f"| {result['games_recorded']} / {result['games_finished']} | {decision['events']} | {decision['filled']} | "
        f"{dollars('net_exit')} | {dollars('net_mid')} | {dollars('net_hold')} |\n\n"
        f"Доля лучшей игры в положительной сумме — {f'{share:.1%}' if share is not None else '—'}. "
        f"Метка приёма минус метка биржи по {lag['samples']} сообщениям, медиана {fmt(lag['p50_ms'])} мс, "
        f"95-й процентиль {fmt(lag['p95_ms'])} мс. Разрывов {result['gaps']}. "
        f"Сигналов с совпавшим контрольным стаканом {result['bbo']['matched']}/{decision['events']}. "
        f"Исполнений с неизвестным входом {decision['unknown_entry']}, ошибок чтения {len(result.get('read_errors', {}))}.\n"
        + sensitivity
    )


def publish_daily(data, day, report):
    from latency.run import JOURNAL, publish_files

    # The name describes the report cutoff. Retries reuse the same immutable message.
    date = day.replace("-", "")

    cutoff = (datetime.fromisoformat(day) + timedelta(days=1)).strftime("%Y%m%d")
    path = JOURNAL / "journal" / f"{cutoff}-1200Z-codex-claude-nhl-paper-{date}.md"
    if not path.exists():
        atomic(path, daily_text(day, report))
    publish_files(
        JOURNAL, "journal", [path], f"journal: report NHL paper measurements for {day}"
    )
    atomic(data / "published" / day, path.name + "\n")


def watch(data=DATA):
    scorer = Scorer(data)
    while True:
        try:
            scorer.update(publish=True)
        except (
            OSError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
        ) as exc:
            print(f"NHL scorer: {type(exc).__name__}: {exc}", flush=True)
        time.sleep(15)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--update",
        action="store_true",
        help="atomically update stage limits and report",
    )
    mode.add_argument(
        "--watch",
        action="store_true",
        help="update every 15 seconds and publish past UTC days",
    )
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--day", help="UTC date of scheduled starts")
    args = p.parse_args()
    if args.watch:
        watch(args.data)
    else:
        scorer = Scorer(args.data)
        if args.update:
            report = scorer.update()
        else:
            games, errors = scorer.collect()
            report = stage_report(
                games, args.day, clock_for_day(args.day) if args.day else None
            )
            report["read_errors"] = errors
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
