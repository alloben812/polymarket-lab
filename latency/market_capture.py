"""Local receipt-time recording of Polymarket's public market WebSocket.

capture(event, outdir) blocks through T+300s and returns a JSON-serializable
summary. Every run creates an exclusive, owner-readable JSONL tape in outdir.
The socket reader stamps each completed data message before JSON parsing or disk I/O.
"""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
from queue import SimpleQueue
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from websockets.exceptions import WebSocketException
from websockets.frames import DATA_OPCODES, Frame
from websockets.sync.client import ClientConnection, connect


WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
GAMMA = "https://gamma-api.polymarket.com/events/slug/"
MAPPINGS = Path(__file__).resolve().parent / "mapping"
PRE_MS, POST_MS = 120_000, 300_000
VOLUME_WINDOW_MS = 10_000
GROUPS = {
    "events": "primary",
    "conditional_events": "conditional",
    "related_events": "related",
}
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
    req = Request(
        GAMMA + slug,
        headers={
            "User-Agent": "release-timing-probe/1.0 (market data research)",
            "Accept": "application/json",
        },
    )
    with urlopen(req, timeout=5) as response:
        return json.load(response)


def is_open(row):
    return (
        not row.get("closed")
        and row.get("active") is not False
        and row.get("acceptingOrders", row.get("accepting_orders")) is not False
        and row.get("enableOrderBook") is not False
        and not row.get("archived")
    )


def parse_array(value):
    return json.loads(value) if isinstance(value, str) else value


def mapped_pair(market):
    return market.get("tokens") or {
        "Yes": market["yes_token"],
        "No": market["no_token"],
    }


def gamma_pair(market):
    return dict(
        zip(
            parse_array(market["outcomes"]),
            parse_array(market["clobTokenIds"]),
            strict=True,
        )
    )


def load_targets(event, getter=gamma_event):
    """Prefer live open status; retain auditable mapped tokens on a Gamma outage."""
    specs = {}
    audit = {"errors": [], "closed_market_ids": [], "unmapped_open_market_ids": []}
    selected = event.get("event_slugs") or event.get("event_slug") or []
    if isinstance(selected, str):
        selected = [selected]
    if not isinstance(selected, list) or any(not isinstance(s, str) for s in selected):
        raise ValueError("invalid selected event slugs")
    if mapping := event.get("mapping"):
        if mapping not in ("cpi", "employment", "fomc", "jolts"):
            raise ValueError("unknown mapping")
        data = json.loads((MAPPINGS / f"{mapping}.json").read_text())
        if release_ms(data["release_at_utc"]) != release_ms(event["at"]):
            raise ValueError("mapping is for a different release time")
        for group, category in GROUPS.items():
            for entry in data.get(group, []):
                if entry["slug"] in selected or (
                    not selected and category == "primary"
                ):
                    specs.setdefault(entry["slug"], (category, entry))
        if set(selected) - specs.keys():
            raise ValueError("selected slug missing from pinned mapping")
    else:
        specs.update({slug: ("explicit", None) for slug in selected})
    if not specs:
        raise ValueError("a mapping or public event slug is required")

    tokens = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        lookups = {slug: pool.submit(getter, slug) for slug in specs}
        for slug, (category, entry) in specs.items():
            try:
                live = lookups[slug].result()
            except (OSError, ValueError) as exc:
                audit["errors"].append(
                    {"slug": slug, "reason": "Gamma_" + type(exc).__name__}
                )
                if (
                    entry is None
                    or isinstance(exc, HTTPError)
                    and exc.code in (403, 429, 451)
                ):
                    continue
                live = None
            if live is not None and (
                not isinstance(live, dict)
                or live.get("slug") != slug
                or not isinstance(live.get("markets"), list)
                or (entry and str(live.get("id")) != str(entry["event_id"]))
            ):
                audit["errors"].append(
                    {"slug": slug, "reason": "Gamma_event_identity_mismatch"}
                )
                continue
            current = {} if live is None else {str(m["id"]): m for m in live["markets"]}
            rows = (
                {str(m["market_id"]): m for m in entry["markets"]} if entry else current
            )
            if live is not None and entry:
                audit["unmapped_open_market_ids"].extend(
                    k for k in current.keys() - rows.keys() if is_open(current[k])
                )
            for mid, row in rows.items():
                raw = current.get(mid)
                if live is not None and raw is None:
                    audit["errors"].append(
                        {"slug": slug, "market_id": mid, "reason": "missing_from_Gamma"}
                    )
                    continue
                if not is_open(raw or row) or (live is not None and not is_open(live)):
                    audit["closed_market_ids"].append(mid)
                    continue
                try:
                    pair = mapped_pair(row) if entry else gamma_pair(raw)
                    if raw is not None and (
                        pair != gamma_pair(raw) or row["slug"] != raw["slug"]
                    ):
                        raise ValueError("token mapping changed")
                    if (
                        len(pair) != 2
                        or len(set(pair.values())) != 2
                        or not all(
                            isinstance(v, str) and v.isascii() and v.isdigit()
                            for v in pair.values()
                        )
                    ):
                        raise ValueError("invalid binary pair")
                    condition = row.get("condition_id") or row.get("conditionId")
                    if not condition or (
                        raw is not None and condition != raw["conditionId"]
                    ):
                        raise ValueError("condition ID changed")
                    metadata = {
                        "event_slug": slug,
                        "category": category,
                        "market_id": mid,
                        "market_slug": row["slug"],
                        "condition_id": condition,
                        "question": row.get("question"),
                        "label": row.get("label", row.get("groupItemTitle")),
                        "open_status_source": "Gamma"
                        if raw is not None
                        else "stored_mapping",
                    }
                    if any(
                        t in tokens
                        and (tokens[t]["market_id"], tokens[t]["outcome"])
                        != (mid, side)
                        for side, t in pair.items()
                    ):
                        raise ValueError("token reused across outcomes")
                    for side, token in pair.items():
                        tokens.setdefault(token, dict(metadata, outcome=side))
                except (KeyError, ValueError, TypeError) as exc:
                    audit["errors"].append(
                        {
                            "slug": slug,
                            "market_id": mid,
                            "reason": "identity_" + type(exc).__name__,
                        }
                    )
    return tokens, audit


def number(value):
    """Normalize numeric strings for comparison without binary rounding."""
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not n.is_finite() or n < 0 or n > Decimal("1e18") or (n and n.adjusted() < -30):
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
        if not isinstance(kind, str):
            raise ValueError("unknown envelope")
        base = {"event_type": kind, **numbers(e, ("timestamp",))}
        if kind == "price_change":
            by_token = defaultdict(list)
            for change in e["price_changes"]:
                tid = change.get("asset_id")
                if tid not in tokens:
                    continue
                if "market" in e and e["market"] != tokens[tid]["condition_id"]:
                    raise ValueError("condition mismatch")
                side = change.get("side")
                kv = numbers(change, ("price", "size", "best_bid", "best_ask"))
                if (
                    side not in ("BUY", "SELL")
                    or not {"price", "size"} <= kv.keys()
                    or any(Decimal(v) > 1 for k, v in kv.items() if k != "size")
                ):
                    raise ValueError("invalid price change")
                by_token[tid].append(dict(kv, side=side))
            for tid, changes in by_token.items():
                yield dict(base, asset_id=tid, price_changes=changes)
            continue
        tid = e.get("asset_id")
        if tid not in tokens:
            continue
        if "market" in e and e["market"] != tokens[tid]["condition_id"]:
            raise ValueError("condition mismatch")
        base["asset_id"] = tid
        if kind == "book":
            yield dict(
                base,
                bids=price_levels(e.get("bids")),
                asks=price_levels(e.get("asks")),
                **numbers(e, ("last_trade_price", "tick_size")),
            )
        elif kind == "last_trade_price":
            kv = numbers(e, ("price", "size", "fee_rate_bps"))
            if "price" not in kv or Decimal(kv["price"]) > 1:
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
        elif kind not in ("new_market", "market_resolved"):
            raise ValueError("unknown event for a subscribed token")


class TokenTape:
    def __init__(self, at, outcome="Yes"):
        self.at = at
        self.outcome = outcome.lower()
        self.segments = []
        self.levels = None
        self.active = False
        self.baseline = {}
        self.changed = {}
        self.first_quote = {}
        self.first_event = self.first_trade = self.prior_trade = self.changed_trade = (
            None
        )
        self.old_ask_trade = self.uncertain_old_ask_trade = None
        self.protocol_trade = self.uncertain_protocol_trade = None
        self.volume_messages = self.volume_unknown = 0
        self.volume_shares = self.volume_dollars = Decimal(0)
        self.volume_signatures = set()
        self.counts = Counter()

    def interrupt(self, last_confirmed):
        if self.active:
            self.segments[-1][1] = max(self.segments[-1][0], last_confirmed)
        self.levels = None
        self.active = False

    def accept(self, e, ms, mono):
        kind = e["event_type"]
        self.counts[kind] += 1
        mark = {
            "received_ms": ms,
            "monotonic_ns": mono,
            "relative_ms": ms - self.at,
            "latency_ms": ms - self.at,
            "exchange_ms": e.get("timestamp"),
            "event_type": kind,
        }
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
                exchange = trade["exchange_ms"]
                if exchange is not None and Decimal(exchange) < self.at:
                    return
                if trade.get("size") == "0":
                    return
                complete = (
                    exchange is not None
                    and trade.get("side") is not None
                    and trade.get("size") is not None
                )
                wanted = {"yes": "BUY", "no": "SELL"}.get(self.outcome)
                effective = Decimal(trade["price"])
                if self.outcome == "no":
                    effective = 1 - effective
                if (
                    wanted
                    and effective < Decimal("0.95")
                    and trade.get("side") in (None, wanted)
                ):
                    match = dict(trade, effective_yes_price=format(effective, "f"))
                    if (
                        exchange is None
                        or Decimal(exchange) < self.at + VOLUME_WINDOW_MS
                    ):
                        if complete:
                            shares = Decimal(trade["size"])
                            self.volume_messages += 1
                            self.volume_shares += shares
                            self.volume_dollars += effective * shares
                            # A repeated signature can be a replay or a different fill.
                            # The market stream does not identify individual fills.
                            self.volume_signatures.add(
                                (Decimal(exchange), effective, shares)
                            )
                        else:
                            self.volume_unknown += 1
                    if complete:
                        self.protocol_trade = self.protocol_trade or match
                    else:
                        self.uncertain_protocol_trade = (
                            self.uncertain_protocol_trade or match
                        )
                old_ask = self.baseline.get("ask", {}).get("price")
                if trade["price"] == old_ask and trade.get("side") != "SELL":
                    if not complete:
                        self.uncertain_old_ask_trade = (
                            self.uncertain_old_ask_trade or trade
                        )
                    else:
                        self.old_ask_trade = self.old_ask_trade or trade
            return
        if kind == "book":
            if not self.active:
                self.segments.append([ms, None])
            self.active = True
            self.levels = {
                side: {
                    Decimal(x["price"]): x["size"]
                    for x in e[side + "s"]
                    if Decimal(x["size"]) > 0
                }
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
                top.update(
                    {
                        s: change["best_" + s]
                        for s in QUOTE_SIDES
                        if "best_" + s in change
                    }
                )
        elif kind == "best_bid_ask":
            top = {s: e["best_" + s] for s in QUOTE_SIDES}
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
            else:
                self.first_quote.setdefault(side, quote)
                base = self.baseline.get(side)
                if base and base["price"] != p:
                    delta = (
                        str(Decimal(p) - Decimal(base["price"]))
                        if p is not None and base["price"] is not None
                        else None
                    )
                    self.changed.setdefault(
                        side, dict(quote, delta=delta, from_price=base["price"])
                    )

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
        covered_at_release = any(
            lo < self.at <= hi for lo, hi in segments if hi is not None
        )
        baseline = self.baseline if covered_at_release else {}

        def qualify(mark):
            if mark is None:
                return None
            relevant = since_release(mark["received_ms"] + 1)
            # An earlier change may have occurred and reverted during a gap.
            lower = min(
                (max(0, g[0] - self.at) for g in relevant), default=mark["relative_ms"]
            )
            return dict(
                mark,
                coverage="gap_before_or_at_receipt" if relevant else "continuous",
                possible_first_relative_ms=[lower, mark["relative_ms"]],
            )

        def first_match(mark, unknown):
            result = qualify(mark)
            if result and unknown and unknown["monotonic_ns"] <= result["monotonic_ns"]:
                result["coverage"] = "earlier_unclassified_trade"
                lower = result["possible_first_relative_ms"]
                lower[0] = min(lower[0], unknown["relative_ms"])
            return result

        unknown = self.uncertain_old_ask_trade
        old = first_match(self.old_ask_trade, unknown)
        protocol = first_match(self.protocol_trade, self.uncertain_protocol_trade)
        if not baseline or baseline["ask"]["price"] is None:
            old, old_status = None, "no_pre_release_quote"
        elif old:
            old_status = "observed"
        elif unknown or post_gaps:
            old_status = "incomplete_coverage"
        else:
            old_status = "no_trade_observed"

        volume_end = self.at + VOLUME_WINDOW_MS
        window_covered = (
            start <= self.at and end >= volume_end and not since_release(volume_end)
        )
        result = {
            "protocol_volume_10s": {
                "messages": self.volume_messages,
                "raw_shares": format(self.volume_shares, "f"),
                "raw_effective_yes_usd": format(self.volume_dollars, "f"),
                "repeat_signatures": self.volume_messages - len(self.volume_signatures),
                "unclassified_messages": self.volume_unknown,
                "coverage": "continuous" if window_covered else "incomplete",
                "unique_fills_verified": False,
            },
            "coverage_segments_ms": segments,
            "coverage_gaps_ms": gaps,
            "event_counts": dict(self.counts),
            "baseline": baseline,
            "pre_release_trade": self.prior_trade,
            "first_old_ask_trade": old,
            "old_ask_trade_status": old_status,
            "first_unclassified_old_ask_trade": qualify(unknown) if baseline else None,
            "first_protocol_trade": protocol,
            "first_unclassified_protocol_trade": qualify(self.uncertain_protocol_trade),
            "protocol_trade_status": "observed"
            if protocol
            else "incomplete_coverage"
            if self.uncertain_protocol_trade or post_gaps
            else "no_trade_observed",
            "first_post_event": qualify(self.first_event),
            "first_trade": qualify(self.first_trade),
            "first_changed_trade": qualify(self.changed_trade),
            "trade_status": "observed"
            if self.first_trade
            else "incomplete_coverage"
            if post_gaps
            else "no_trade_observed",
        }
        for side in QUOTE_SIDES:
            result["first_post_" + side] = qualify(self.first_quote.get(side))
            result["first_moved_" + side] = (
                qualify(self.changed.get(side)) if baseline else None
            )
            if side not in baseline:
                status = "no_pre_release_quote"
            elif side in self.changed:
                status = "observed"
            elif post_gaps:
                status = "incomplete_coverage"
            elif side not in self.first_quote:
                status = "no_post_release_quote"
            else:
                status = "no_price_change_observed"
            result[side + "_status"] = status
        return result


class ReceiptConnection(ClientConnection):
    """Timestamp complete messages in the socket reader, before consumer backlog."""

    def __init__(self, *args, **kwargs):
        self.receipts = SimpleQueue()
        super().__init__(*args, **kwargs)

    def process_event(self, event):
        if isinstance(event, Frame) and event.fin and event.opcode in DATA_OPCODES:
            self.receipts.put((time.time_ns(), time.monotonic_ns()))
        super().process_event(event)


def exclusive(path):
    return os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
        "w",
        encoding="utf-8",
    )


def emit(file, row):
    file.write(
        json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )
    file.flush()


def merge_gaps(spans):
    merged = []
    for lo, hi in sorted(spans):
        if merged and lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return merged


def record_stream(tokens, start, at, end, file):
    tapes = {token: TokenTape(at, meta["outcome"]) for token, meta in tokens.items()}
    faults = []
    subscriptions = []
    planned = start
    connections = max_delay = 0
    delay = 0.5
    hard_end = time.monotonic() + max(0, (end - now_ms()) / 1000) + 1
    while tokens and now_ms() <= end and time.monotonic() < hard_end:
        last_confirmed = None
        try:
            # The documented data channel is public and takes only token IDs.
            with connect(
                WS,
                proxy=None,
                create_connection=ReceiptConnection,
                open_timeout=3,
                close_timeout=0.5,
                ping_interval=None,
                max_queue=128,
                max_size=16 << 20,
            ) as ws:
                sleep_until(start)
                if now_ms() >= end:
                    break
                sent = now_ms()
                ws.send(
                    json.dumps(
                        {
                            "type": "market",
                            "assets_ids": sorted(tokens),
                            "custom_feature_enabled": True,
                        }
                    )
                )
                connections += 1
                completed = now_ms()
                sub = {
                    "connection": connections,
                    "planned_ms": planned,
                    "sent_ms": sent,
                    "completed_ms": completed,
                    "late_ms": sent - planned,
                }
                subscriptions.append(sub)
                emit(file, {"record": "subscription", "received_ms": completed, **sub})
                ping_at = time.monotonic() + 5
                prev_clock = (time.time_ns(), time.monotonic_ns())
                while time.monotonic() < hard_end:
                    remaining = (end - now_ms()) / 1000
                    if time.monotonic() >= ping_at and remaining > 0:
                        ws.send("PING")
                        ping_at = time.monotonic() + 5
                    try:
                        frame = ws.recv(timeout=max(0, min(1, remaining)), decode=False)
                    except TimeoutError:
                        if now_ms() - (last_confirmed or sent) > 12_000:
                            raise ConnectionError("receive timeout")
                        if now_ms() >= end:
                            break
                        continue
                    wall_ns, mono_ns = ws.receipts.get_nowait()
                    ms = wall_ns // 1_000_000
                    drift_ns = (wall_ns - prev_clock[0]) - (mono_ns - prev_clock[1])
                    if (
                        abs(drift_ns) > 50_000_000
                        or ms - (last_confirmed or sent) > 12_000
                    ):
                        raise ConnectionError(
                            "clock discontinuity or silent connection"
                        )
                    prev_clock = (wall_ns, mono_ns)
                    if ms > end:
                        last_confirmed = end
                        break
                    if ms < start or last_confirmed is not None and ms < last_confirmed:
                        raise ConnectionError("receipt clock moved backwards")
                    max_delay = max(
                        max_delay, (time.monotonic_ns() - mono_ns) // 1_000_000
                    )
                    if frame == b"PONG":
                        emit(
                            file,
                            {
                                "record": "heartbeat",
                                "received_ms": ms,
                                "monotonic_ns": mono_ns,
                            },
                        )
                    else:
                        rows = list(safe_events(json.loads(frame), tokens))
                        if rows:
                            emit(
                                file,
                                {
                                    "record": "market",
                                    "connection": connections,
                                    "received_ms": ms,
                                    "received_ns": wall_ns,
                                    "monotonic_ns": mono_ns,
                                    "events": rows,
                                },
                            )
                            for row in rows:
                                tapes[row["asset_id"]].accept(row, ms, mono_ns)
                    last_confirmed = ms
                    delay = 0.5
        except (
            OSError,
            WebSocketException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as err:
            fault = {
                "record": "interruption",
                "planned_subscribe_ms": planned,
                "detected_ms": now_ms(),
                "last_confirmed_ms": last_confirmed,
                "reason": type(err).__name__,
            }
            faults.append(fault)
            emit(file, fault)
        finally:
            for tape in tapes.values():
                if tape.active:
                    tape.interrupt(
                        last_confirmed if last_confirmed is not None else start
                    )
        if now_ms() < end:
            planned = max(start, now_ms() + round(delay * 1000))
            time.sleep(max(0, min(delay, (end - now_ms()) / 1000)))
            delay = min(4.0, delay * 2)
    summaries = {
        t: {**meta, **tapes[t].summarize(start, end)} for t, meta in tokens.items()
    }
    gaps = merge_gaps(
        gap for row in summaries.values() for gap in row["coverage_gaps_ms"]
    )
    if not tokens:
        gaps = [[start, end]]
    return {
        "tokens": summaries,
        "gaps": gaps,
        "interruptions": faults,
        "connections": connections,
        "subscriptions": subscriptions,
        "startup_late_ms": subscriptions[0]["sent_ms"] - start
        if subscriptions
        else None,
        "max_reader_to_writer_delay_ms": max_delay,
    }


def _capture(event, outdir, start, at, end):
    """Use an explicit window internally so live smoke tests get their own clock."""
    dest = Path(outdir)
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    sleep_until(start - 15_000)
    expired = now_ms() >= end
    if expired:
        tokens, audit = {}, {"errors": ["window_missed"]}
    else:
        tokens, audit = load_targets(event)
    meta = {
        "release_at": event["at"],
        "window_start_ms": start,
        "release_ms": at,
        "window_end_ms": end,
        "receipt_clock": "local UTC milliseconds at complete WebSocket data frame; local monotonic ns",
        "discovery": audit,
        "token_count": len(tokens),
    }
    with exclusive(dest / "manifest.json") as manifest:
        emit(manifest, {**meta, "tokens": tokens})
    with exclusive(dest / "market.jsonl") as file:
        observed = record_stream(tokens, start, at, end, file)
    if expired:
        status = "window_missed"
    elif not tokens:
        status = "no_targets"
    elif not any(
        row["event_counts"].get("book") for row in observed["tokens"].values()
    ):
        status = "no_snapshots"
    elif (
        audit["errors"]
        or audit["unmapped_open_market_ids"]
        or audit["closed_market_ids"]
        or any(row["coverage_gaps_ms"] for row in observed["tokens"].values())
    ):
        status = "partial"
    else:
        status = "observed"
    result = {**meta, "status": status, **observed}
    with exclusive(dest / "summary.json") as summary:
        emit(summary, result)
    return result


def capture(event, outdir):
    """Record only subscribed public Polymarket messages in the stated release window."""
    at = release_ms(event["at"])
    return _capture(event, outdir, at - PRE_MS, at, at + POST_MS)
