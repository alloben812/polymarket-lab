"""Local receipt-time recording of Polymarket's public market WebSocket.

capture(event, outdir) blocks through T+300s and returns a JSON-serializable
summary. Every run creates an exclusive, owner-readable JSONL tape in outdir.
Use --smoke for a short connectivity test with an explicitly unrelated clock.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect


WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
GAMMA = "https://gamma-api.polymarket.com/events/slug/"
MAPPINGS = Path(__file__).resolve().parent / "mapping"
PRE_MS, POST_MS = 120_000, 300_000
GROUPS = {"events": "primary", "conditional_events": "conditional", "related_events": "related"}
QUOTE_SIDES = ("bid", "ask")


def now_ms():
    return time.time_ns() // 1_000_000


def release_ms(at):
    dt = datetime.fromisoformat(at)
    if dt.utcoffset() is None:
        raise ValueError("release time requires an explicit UTC offset")
    return int(dt.timestamp() * 1000)


def sleep_until(target):
    while (left := target - now_ms()) > 0:
        time.sleep(min(left / 1000, 2))


def gamma_event(slug):
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise ValueError("invalid public Gamma event slug")
    req = Request(GAMMA + slug, headers={"User-Agent": "polymarket-lab/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=5) as response:
        return json.load(response)


def is_open(row):
    return (not row.get("closed") and row.get("active") is not False
            and row.get("acceptingOrders", row.get("accepting_orders")) is not False
            and row.get("enableOrderBook") is not False and not row.get("archived"))


def parse_array(value):
    return json.loads(value) if isinstance(value, str) else value


def mapped_pair(market):
    return market.get("tokens") or {"Yes": market["yes_token"], "No": market["no_token"]}


def gamma_pair(market):
    return dict(zip(parse_array(market["outcomes"]), parse_array(market["clobTokenIds"]), strict=True))


def load_targets(event, getter=gamma_event):
    """Prefer live open status; retain auditable mapped tokens on a Gamma outage."""
    specs = {}
    audit = {"errors": [], "closed_market_ids": [], "unmapped_open_market_ids": []}
    if mapping := event.get("mapping"):
        if mapping not in ("cpi", "employment", "fomc", "jolts"):
            raise ValueError("unknown mapping")
        data = json.loads((MAPPINGS / f"{mapping}.json").read_text())
        if release_ms(data["release_at_utc"]) != release_ms(event["at"]):
            raise ValueError("mapping is for a different release time")
        for group, category in GROUPS.items():
            for entry in data.get(group, []):
                specs.setdefault(entry["slug"], (category, entry))
    extra = event.get("event_slugs") or event.get("event_slug") or []
    for slug in ([extra] if isinstance(extra, str) else extra):
        specs.setdefault(slug, ("explicit", None))
    if not specs:
        raise ValueError("a mapping or public event slug is required")

    tokens = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        lookups = {slug: pool.submit(getter, slug) for slug in specs}
        for slug, (category, entry) in specs.items():
            try:
                live = lookups[slug].result()
                if live.get("slug") != slug or not isinstance(live.get("markets"), list):
                    raise ValueError("unexpected Gamma event")
            except (OSError, KeyError, TypeError, ValueError) as exc:
                audit["errors"].append({"slug": slug, "reason": "Gamma_" + type(exc).__name__})
                if entry is None:
                    continue
                live = None
            current = {} if live is None else {str(m["id"]): m for m in live["markets"]}
            rows = ({str(m["market_id"]): m for m in entry["markets"]} if entry else current)
            if live is not None and entry:
                audit["unmapped_open_market_ids"].extend(k for k in current.keys() - rows.keys() if is_open(current[k]))
            for mid, row in rows.items():
                raw = current.get(mid)
                if live is not None and raw is None:
                    audit["errors"].append({"slug": slug, "market_id": mid, "reason": "missing_from_Gamma"})
                    continue
                if not is_open(raw or row) or (live is not None and not is_open(live)):
                    audit["closed_market_ids"].append(mid)
                    continue
                try:
                    pair = mapped_pair(row) if entry else gamma_pair(raw)
                    if raw is not None and pair != gamma_pair(raw):
                        raise ValueError("token mapping changed")
                    if len(pair) != 2 or len(set(pair.values())) != 2 or not all(
                        isinstance(v, str) and v.isascii() and v.isdigit() for v in pair.values()
                    ):
                        raise ValueError("invalid binary pair")
                    condition = row.get("condition_id") or row.get("conditionId")
                    if not condition or (raw is not None and condition != raw["conditionId"]):
                        raise ValueError("condition ID changed")
                    metadata = {"event_slug": slug, "category": category, "market_id": mid,
                                "market_slug": row["slug"], "condition_id": condition,
                                "question": row.get("question"), "label": row.get("label", row.get("groupItemTitle")),
                                "open_status_source": "Gamma" if raw is not None else "stored_mapping"}
                    if any(t in tokens and (tokens[t]["market_id"], tokens[t]["outcome"]) != (mid, side)
                           for side, t in pair.items()):
                        raise ValueError("token reused across outcomes")
                    for side, token in pair.items():
                        tokens.setdefault(token, dict(metadata, outcome=side))
                except (KeyError, ValueError, TypeError) as exc:
                    audit["errors"].append({"slug": slug, "market_id": mid, "reason": str(exc)})
    return tokens, audit


def number(value):
    """Normalize numeric strings for comparison without binary rounding."""
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not n.is_finite() or n < 0 or n > Decimal("1e18"):
        return None
    return format(n.normalize(), "f") if n else "0"


def numbers(obj, keys):
    return {k: v for k in keys if (v := number(obj.get(k))) is not None}


def price_levels(rows):
    if not isinstance(rows, list):
        raise ValueError("missing book levels")
    result = []
    for row in rows:
        kv = numbers(row, ("price", "size"))
        if len(kv) != 2 or Decimal(kv["price"]) > 1:
            raise ValueError("invalid book level")
        result.append(kv)
    return result


def safe_events(payload, tokens):
    """Allowlist public price/size fields. Never archive arbitrary server text or identity fields."""
    for e in payload if isinstance(payload, list) else [payload]:
        if not isinstance(e, dict):
            raise ValueError("unexpected market payload")
        kind = e.get("event_type")
        base = {"event_type": kind, **numbers(e, ("timestamp",))}
        if kind == "price_change":
            by_token = defaultdict(list)
            for change in e["price_changes"]:
                tid = change.get("asset_id")
                if tid not in tokens:
                    continue
                side = change.get("side")
                kv = numbers(change, ("price", "size", "best_bid", "best_ask"))
                if side not in ("BUY", "SELL") or not {"price", "size"} <= kv.keys():
                    raise ValueError("invalid price change")
                by_token[tid].append(dict(kv, side=side))
            for tid, changes in by_token.items():
                yield dict(base, asset_id=tid, price_changes=changes)
            continue
        tid = e.get("asset_id")
        if tid not in tokens:
            continue
        base["asset_id"] = tid
        if kind == "book":
            yield dict(base, bids=price_levels(e.get("bids")), asks=price_levels(e.get("asks")),
                       **numbers(e, ("last_trade_price", "tick_size")))
        elif kind == "last_trade_price":
            kv = numbers(e, ("price", "size", "fee_rate_bps"))
            if "price" not in kv:
                raise ValueError("invalid trade")
            if e.get("side") in ("BUY", "SELL"):
                kv["side"] = e["side"]
            yield dict(base, **kv)
        elif kind == "best_bid_ask":
            kv = numbers(e, ("best_bid", "best_ask", "spread"))
            if not {"best_bid", "best_ask"} <= kv.keys():
                raise ValueError("invalid top of book")
            yield dict(base, **kv)
        elif kind == "tick_size_change":
            yield dict(base, **numbers(e, ("old_tick_size", "new_tick_size")))


class TokenTape:
    def __init__(self, at):
        self.at = at
        self.segments = []
        self.levels = None
        self.active = False
        self.baseline = {}
        self.changed = {}
        self.first_quote = {}
        self.first_event = self.first_trade = self.prior_trade = self.changed_trade = None
        self.counts = Counter()

    def interrupt(self, last_confirmed):
        if self.active:
            self.segments[-1][1] = max(self.segments[-1][0], last_confirmed)
        self.levels = None
        self.active = False

    def accept(self, e, ms, mono):
        kind = e["event_type"]
        self.counts[kind] += 1
        mark = {"received_ms": ms, "monotonic_ns": mono, "relative_ms": ms - self.at,
                "exchange_ms": e.get("timestamp"), "event_type": kind}
        post = ms >= self.at
        if post and self.first_event is None:
            self.first_event = mark
        if kind == "last_trade_price":
            trade = {**mark, **{k: e[k] for k in ("price", "size", "side") if k in e}}
            if not post:
                self.prior_trade = trade
            else:
                self.first_trade = self.first_trade or trade
                if self.prior_trade and trade["price"] != self.prior_trade["price"]:
                    self.changed_trade = self.changed_trade or trade
            return
        if kind == "book":
            if not self.active:
                self.segments.append([ms, None])
            self.active = True
            self.levels = {
                side: {Decimal(x["price"]): x["size"] for x in e[side+"s"] if Decimal(x["size"]) > 0}
                for side in QUOTE_SIDES
            }
        if not self.active or kind not in ("book", "price_change", "best_bid_ask"):
            return
        top = {}
        if kind == "price_change":
            for change in e["price_changes"]:
                side = "bid" if change["side"] == "BUY" else "ask"
                price = Decimal(change["price"])
                if change["size"] == "0":
                    self.levels[side].pop(price, None)
                else:
                    self.levels[side][price] = change["size"]
                top.update({s: change["best_"+s] for s in QUOTE_SIDES if "best_"+s in change})
        elif kind == "best_bid_ask":
            top = {s: e["best_"+s] for s in QUOTE_SIDES}
        for side, optimum in (("bid", max), ("ask", min)):
            if side in top:
                p = top[side]
                # CLOB top-of-book uses 0/1 for an absent bid/ask, respectively.
                if (side, p) in (("bid", "0"), ("ask", "1")):
                    p = None
            else:
                level = optimum(self.levels[side], default=None)
                p = format(level, "f") if level is not None else None
            quote = dict(mark, price=p)
            if not post:
                self.baseline[side] = quote
            elif p is not None:
                self.first_quote.setdefault(side, quote)
                base = self.baseline.get(side)
                if base and base["price"] is not None and base["price"] != p:
                    delta = Decimal(p) - Decimal(base["price"])
                    self.changed.setdefault(side, dict(quote, delta=str(delta), from_price=base["price"]))

    def summarize(self, start, end):
        segments = self.segments
        # A new connection needs a fresh snapshot for this particular token.
        gaps, cursor = [], start
        for lo, hi in segments:
            if lo > cursor:
                gaps.append([cursor, lo])
            cursor = max(cursor, lo, hi if hi is not None else lo)
        if cursor < end:
            gaps.append([cursor, end])

        def since_release(until):
            return [g for g in gaps if g[1] > self.at and g[0] < until]

        post_gaps = since_release(end)
        def qualify(mark):
            if mark is None:
                return None
            relevant = since_release(mark["received_ms"] + 1)
            # An earlier change may have occurred and reverted during a gap.
            lower = min((max(0, g[0] - self.at) for g in relevant), default=mark["relative_ms"])
            return dict(mark, coverage="gap_before_or_at_receipt" if relevant else "continuous",
                        possible_first_relative_ms=[lower, mark["relative_ms"]])
        result = {"coverage_segments_ms": segments, "coverage_gaps_ms": gaps, "event_counts": dict(self.counts),
                  "baseline": self.baseline, "pre_release_trade": self.prior_trade,
                  "first_post_event": qualify(self.first_event), "first_trade": qualify(self.first_trade),
                  "first_changed_trade": qualify(self.changed_trade),
                  "trade_status": "observed" if self.first_trade else
                                  "incomplete_coverage" if post_gaps else "no_trade_observed"}
        for side in QUOTE_SIDES:
            result["first_post_"+side] = qualify(self.first_quote.get(side))
            result["first_moved_"+side] = qualify(self.changed.get(side))
            baseline = self.baseline.get(side)
            if baseline is None or baseline["price"] is None:
                status = "no_pre_release_quote"
            elif side in self.changed:
                status = "observed"
            elif post_gaps:
                status = "incomplete_coverage"
            elif side not in self.first_quote:
                status = "no_post_release_quote"
            else:
                status = "no_price_change_observed"
            result[side+"_status"] = status
        return result
