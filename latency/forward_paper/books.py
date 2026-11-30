"""Receipt-time depth for delayed paper fills. Each socket frame is applied as a unit."""

from collections import deque
from decimal import Decimal as D


class TokenHistory:
    def __init__(self):
        self.levels = None
        self.last_base = 0
        self.log = deque()
        self.quoted = None
        self.exchange_ms = None

    def invalidate(self, ms):
        if self.levels is not None:
            self.log.append((ms, True, None, None))
        self.levels = self.quoted = None

    def update(self, ms, events):
        if self.log and ms < self.log[-1][0]:
            self.__init__()
        changes = []
        fresh = False
        for e in events:
            kind = e["event_type"]
            ts = e.get("timestamp")
            if not (
                type(ts) is int
                and ts >= 0
                or isinstance(ts, str)
                and ts.isascii()
                and ts.isdigit()
            ):
                self.invalidate(ms)
                continue
            ts = int(ts)
            stale = self.exchange_ms is not None and ts < self.exchange_ms
            self.exchange_ms = max(ts, self.exchange_ms or 0)
            if kind == "book":
                next_levels = {
                    side: {
                        D(x["price"]): D(x["size"]) for x in e[side] if D(x["size"]) > 0
                    }
                    for side in ("bids", "asks")
                }
                if any(
                    len({D(x["price"]) for x in e[side]}) != len(e[side])
                    for side in ("bids", "asks")
                ):
                    self.invalidate(ms)
                    continue
                if stale:
                    if self.levels != next_levels:
                        self.invalidate(ms)
                    continue
                self.levels = next_levels
                self.quoted = None
                fresh = True
            elif stale:
                if kind == "price_change":
                    self.invalidate(ms)
                continue
            elif kind == "price_change" and self.levels is not None:
                for x in e["price_changes"]:
                    side = "bids" if x["side"] == "BUY" else "asks"
                    price, size = D(x["price"]), D(x["size"])
                    if size:
                        self.levels[side][price] = size
                    else:
                        self.levels[side].pop(price, None)
                    changes.append((side, price, size))
                    if x.get("best_bid") is not None and x.get("best_ask") is not None:
                        self.quoted = (D(x["best_bid"]), D(x["best_ask"]))
            elif kind == "best_bid_ask":
                self.quoted = (D(e["best_bid"]), D(e["best_ask"]))
        if self.levels is None:
            return
        base = fresh or not self.log or ms - self.last_base >= 1000
        if base:
            self.last_base = ms
            data = {s: level.copy() for s, level in self.levels.items()}
        else:
            data = changes
        if not base and not changes and self.log[-1][3] == self.quoted:
            return
        self.log.append((ms, base, data, self.quoted))
        # Keep the latest complete anchor at or before the trailing horizon.
        if base:
            while self.log and self.log[0][0] < ms - 20000:
                self.log.popleft()
            while self.log and not self.log[0][1]:
                self.log.popleft()

    def at(self, ms):
        if not self.log:
            return
        rows = []
        for t, base, data, expected in reversed(self.log):
            if t > ms:
                continue
            rows.append((base, data, expected))
            if base:
                break
        if not rows or not rows[-1][0]:
            return
        quote = rows[0][2]
        _, full, _ = rows.pop()
        if full is None:
            return
        levels = {s: level.copy() for s, level in full.items()}
        for _, changes, _ in reversed(rows):
            for side, p, n in changes:
                if n:
                    levels[side][p] = n
                else:
                    levels[side].pop(p, None)
        bid, ask = max(levels["bids"], default=D(0)), min(levels["asks"], default=D(1))
        if (levels["bids"] and levels["asks"] and bid >= ask) or (
            quote and quote != (bid, ask)
        ):
            return
        return {
            s: [[str(p), str(level[p])] for p in sorted(level, reverse=s == "bids")]
            for s, level in levels.items()
        }


class Books:
    def __init__(self):
        self.tokens = {}
        self.confirmed = 0

    def clear(self):
        self.tokens.clear()
        self.confirmed = 0

    def reset_tokens(self, ids):
        for token in ids:
            self.tokens.pop(token, None)

    def frame(self, ms, events):
        grouped = {}
        for e in events:
            if e["event_type"] in {"book", "price_change", "best_bid_ask"}:
                grouped.setdefault(e["asset_id"], []).append(e)
        for token, updates in grouped.items():
            self.tokens.setdefault(token, TokenHistory()).update(ms, updates)
        self.confirmed = max(self.confirmed, ms)

    def pair(self, m, ms):
        if not self.confirmed or ms > self.confirmed + 1500:
            return
        pair = {}
        for token in m["tokens"].values():
            h = self.tokens.get(token)
            book = h.at(ms) if h else None
            if book is None:
                return
            pair[token] = book
        return pair
