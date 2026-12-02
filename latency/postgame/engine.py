"""Receipt-clock, paper-only postgame bids on a directly observed two-token book."""

from collections import Counter
from decimal import Decimal, ROUND_FLOOR
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from statistics import median

NS = 1_000_000_000
BUDGET = Decimal("50")
D = Decimal
SPORT_MIN = {
    "soccer": 105,
    "nba": 130,
    "nfl": 180,
    "ncaa-football": 180,
    "cfb": 180,
    "tennis": 60,
    "dota2": 60,
    "cs2": 60,
}
CELLS = {
    f"{capital}|{price}|{model}": (capital, D(price), model)
    for capital in (1000, 5000)
    for price in ("0.995", "0.990")
    for model in ("conservative", "estimated_cancels")
}


def encoded(data):
    return json.dumps(data, separators=(",", ":"), sort_keys=True, allow_nan=False)


def amount(v):
    n = D(str(v))
    if not n.is_finite() or n < 0:
        raise ValueError("invalid price or size")
    return n


def price(v):
    n = amount(v) * 10000
    if n > 10000 or n != n.to_integral_value():
        raise ValueError("unrepresentable price")
    return int(n)


def clean_book():
    return dict(ready=False, bids={}, asks={}, bid=None, ask=None, venue=None)


def book_levels(values):
    levels = {}
    for item in values:
        p, q = (item["price"], item["size"]) if isinstance(item, dict) else item
        key, size = str(price(p)), amount(q)
        if key in levels:
            raise ValueError("duplicate price")
        if size:
            levels[key] = str(size)
    return levels


def top(b):
    return (
        max((int(k) for k in b["bids"]), default=0),
        min((int(k) for k in b["asks"]), default=None),
    )


def venue_ms(e):
    return int(e["venue_ms"]) if e.get("venue_ms") is not None else None


def money(v):
    return str(v)


class Engine:
    """One SQLite transaction per sealed segment. State and the input cursor commit together."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=15)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS markets(cid TEXT PRIMARY KEY,body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS segments(id TEXT PRIMARY KEY,sha TEXT NOT NULL,through INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS accepted_print_keys(cid TEXT,signature TEXT,PRIMARY KEY(cid,signature)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY,cid TEXT NOT NULL,
                at_ns INTEGER NOT NULL,kind TEXT NOT NULL,cell TEXT,segment TEXT NOT NULL,body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS audit_cid ON audit(cid,seq);
        """)
        self._load()

    def _load(self):
        self.ms = {
            cid: json.loads(body)
            for cid, body in self.db.execute("SELECT cid,body FROM markets")
        }
        meta = {k: json.loads(v) for k, v in self.db.execute("SELECT k,v FROM meta")}
        self.through = meta.get("through", 0)
        self.started = meta.get("started", None)
        self.deadline = meta.get("admission_deadline")
        self.ac = meta.get(
            "accounts",
            {
                cell: dict(cash=str(B), committed="0", peak="0")
                for cell, (B, _, _) in CELLS.items()
            },
        )
        self.dirty = set()
        self.due = {}
        for cid in self.ms:
            self._schedule(cid)

    def __enter__(self):
        return self

    def close(self):
        self.db.close()

    def __exit__(self, *_):
        self.close()

    def set_admission_deadline(self, ns):
        """Strict UTC cutoff for signals and placement; existing orders continue through settlement."""
        ns = int(ns)
        if self.deadline == ns:
            return
        if ns < self.through or (self.deadline is not None and ns > self.deadline):
            raise ValueError(
                "cannot retroactively move or extend the admission boundary"
            )
        was_in_transaction = self.db.in_transaction
        self.db.execute(
            "INSERT OR REPLACE INTO meta VALUES('admission_deadline',?)", (encoded(ns),)
        )
        if not was_in_transaction:
            self.db.commit()
        self.deadline = ns
        for cid in self.ms:
            self._schedule(cid)

    def stop_new_orders(self):
        if self.deadline is None or self.deadline > self.through:
            self.set_admission_deadline(self.through)

    def _admitted(self, ns):
        return self.deadline is None or ns < self.deadline

    def _log(self, m, t, kind, cell=None, **fields):
        self.db.execute(
            "INSERT INTO audit(cid,at_ns,kind,cell,segment,body) VALUES(?,?,?,?,?,?)",
            (m["cid"], t, kind, cell, self.segment, encoded(fields)),
        )

    def _cash(self, cell, delta, committed):
        a = self.ac[cell]
        a["cash"] = money(D(a["cash"]) + delta)
        a["committed"] = money(D(a["committed"]) + committed)
        a["peak"] = money(max(D(a["peak"]), D(a["committed"])))
        if (D(a["cash"]) < 0 and not a.get("reversed_payout_ns")) or D(
            a["committed"]
        ) < 0:
            raise ValueError("paper capital invariant")

    def _schedule(self, cid):
        m = self.ms[cid]
        due = []
        if not m["closed"] and not m["q"] and m["since"] is not None:
            q = max(m["eligible_ns"], m["since"] + 300 * NS)
            if self._admitted(q):
                due.append(q)
        if m.get("return_due") is not None:
            due.append(m["return_due"])
        if m["pending"]:
            due.append(m["q"] + NS)
        for o in m["orders"].values():
            if o["state"] == "open":
                due.append(o["end"])
                due.extend(d[0] + NS for d in o["drops"])
        if due:
            self.due[cid] = min(due)
        else:
            self.due.pop(cid, None)

    def advance_before_receipt(self, event, until_ns):
        """Run timers strictly before the receipt or an earlier reporting cutoff."""
        until_ns = min(until_ns, int(event["recv_ns"]))
        if event["kind"] == "gap":
            start = max(self.through, int(event.get("since_ns") or self.through))
            until_ns = min(until_ns, start)
        self._advance(until_ns, False)
        return until_ns

    def _advance(self, t, inclusive):
        # Timers at the same nanosecond see all actual received messages first.
        limit = t if inclusive else t - 1
        while True:
            times = [(v, k) for k, v in self.due.items() if v <= limit]
            if not times:
                return
            tick = min(v for v, k in times)
            cids = sorted(k for v, k in times if v == tick)
            # Cash released at a timestamp may be used by a different market at it.
            for cid in cids:
                m = self.ms[cid]
                self.dirty.add(cid)
                if m.get("return_due") is not None and m["return_due"] <= tick:
                    self._pay(m, tick)
                for cell, o in m["orders"].items():
                    if o["state"] == "open":
                        self._mature(o, tick)
                        if o["end"] <= tick:
                            self._end(m, o, cell, tick, o["end_reason"])
            for cid in cids:
                m = self.ms[cid]
                if (
                    not m["closed"]
                    and not m["q"]
                    and m["since"] is not None
                    and self._admitted(tick)
                    and tick >= max(m["eligible_ns"], m["since"] + 300 * NS)
                ):
                    m["q"], m["side"] = tick, m["high"]
                    m["alive"] = (
                        m["last_book"] is not None and tick - m["last_book"] <= 120 * NS
                    )
                    m["signal_left_open"] = m["left_open"]
                    m["pending"] = m["alive"]
                    self._log(
                        m,
                        tick,
                        "signal",
                        side=m["side"],
                        alive=m["alive"],
                        left_open=m["left_open"],
                        last_book_ns=m["last_book"],
                    )
                if m["pending"] and m["q"] + NS <= tick:
                    self._place(m, tick)
                self._schedule(cid)

    def _place(self, m, t):
        m["pending"] = False
        if not self._admitted(t):
            m["skips"].update({c: "admission_deadline" for c in CELLS})
            return
        b = m["books"][m["side"]]
        bid, ask = top(b)
        for cell, (_, p, _) in CELLS.items():
            units = int(p * 10000)
            shares = (BUDGET / p).quantize(D(".01"), rounding=ROUND_FLOOR)
            reason = None
            if m.get("tick_conflict"):
                reason = "unknown_conflicting_ticks"
            elif not m["tick"] or not all(x["ready"] for x in m["books"].values()):
                reason = "unknown_book_or_tick"
            elif units % m["tick"]:
                reason = "tick"
            elif (b["bid"], b["ask"]) != (bid, ask) or (ask is not None and bid >= ask):
                reason = "unknown_inconsistent_book"
            elif ask is not None and ask <= units:
                reason = "cross"
            elif shares < D(m["minimum"]):
                reason = "minimum_size"
            elif D(self.ac[cell]["cash"]) < BUDGET:
                reason = "capital"
            if reason:
                m["skips"][cell] = reason
                self._log(m, t, "not_placed", cell, reason=reason)
                continue
            ahead = b["bids"].get(str(units), "0")
            end = m["q"] + 21600 * NS
            m["orders"][cell] = dict(
                state="open",
                placed=t,
                initial_ahead=ahead,
                ahead=ahead,
                shares=money(shares),
                filled="0",
                end=end,
                end_reason="six_hours",
                first_fill=None,
                release_ns=None,
                settled_ns=None,
                net=None,
                unknown=False,
                drops=[],
                credits=[],
                estimated_removed="0",
                frozen_later=False,
            )
            self._cash(cell, -BUDGET, BUDGET)
            self._log(
                m,
                t,
                "placed",
                cell,
                side=m["side"],
                price=str(p),
                shares=str(shares),
                ahead=ahead,
                bids_top=sorted(
                    ((int(k), v) for k, v in b["bids"].items()), reverse=True
                )[:5],
                asks_top=sorted((int(k), v) for k, v in b["asks"].items())[:5],
                bid=bid,
                ask=ask,
                tick=m["tick"],
                last_book_ns=m["last_book"],
                source=b.get("last_ref"),
            )

    @staticmethod
    def _upper_fill(o):
        if o["state"] == "censored":
            return D(o["shares"])
        return min(
            D(o["shares"]),
            D(o["filled"])
            + max(D(0), D(o.get("ambiguous_volume", "0")) - D(o["ahead"])),
        )

    def _ambiguous(self, m, cell, o, t, volume, reason):
        # Keep the confirmed queue and process later independent prints normally.
        # Extra volume contributes only to an upper bound on shares and reserved cash.
        size = D(o["shares"]) + D(o["ahead"]) if volume is None else volume
        o["ambiguous_volume"] = str(D(o.get("ambiguous_volume", "0")) + size)
        o["uncertain_prints"] = o.get("uncertain_prints", 0) + 1
        o["unknown"] = True
        if CELLS[cell][2] == "estimated_cancels":
            unmatched = self._offset(o["drops"], size)
            o["credits"] = [r for r in o["credits"] if t - r[0] <= NS]
            if unmatched:
                o["credits"].append([t, str(unmatched)])
        self._log(m, t, reason, cell, row=self.ordinal, possible_volume=str(size))

    def _end(self, m, o, cell, t, reason):
        if o["state"] != "open":
            return
        _, p, _ = CELLS[cell]
        cost = p * self._upper_fill(o)
        o["held_cost"] = str(cost)
        o.update(
            state="ended", end=t, end_reason=reason, release_ns=t, drops=[], credits=[]
        )
        self._cash(cell, BUDGET - cost, -(BUDGET - cost))
        self._log(
            m,
            t,
            "order_end",
            cell,
            reason=reason,
            filled=o["filled"],
            released=str(BUDGET - cost),
        )

    def _censor(self, m, t, why):
        m.update(
            since=None,
            high=None,
            paired=False,
            last_book=None,
            dedup=[],
            mirror=[],
            ws_tick=False,
            tick_sources={},
            tick_venue={},
            tick_conflict=False,
            tick=None,
            gap_ns=t,
        )
        if m["q"] is None:
            m["left_open"] = False
        for tok in m["books"]:
            m["books"][tok] = clean_book()
        if m["pending"]:
            m["pending"] = False
            for c in CELLS:
                m["skips"][c] = "unknown_gap_before_placement"
        for c, o in m["orders"].items():
            if o["state"] == "open":
                if D(o["filled"]) == D(o["shares"]):
                    self._end(m, o, c, t, "fully_filled_before_gap")
                    continue
                o.update(
                    state="censored", unknown=True, end_reason=why, drops=[], credits=[]
                )
                self._log(m, t, "censored", c, known_filled=o["filled"], reason=why)
        self._log(m, t, "gap", reason=why)

    def _resolve(self, m, t, winner, closed_ms=None, *, gamma=True):
        if winner and winner not in m["tokens"]:
            raise ValueError("foreign winner")
        if winner and (
            m.get("winner") not in (None, winner)
            or m.get("ws_winner") not in (None, winner)
        ):
            m["outcome_conflict"] = True
            self._log(m, t, "outcome_conflict", winner=winner, gamma=gamma)
        if not gamma and winner:
            m["ws_winner"] = winner
        if m["pending"]:
            m["skips"].update({c: "closed_before_placement" for c in CELLS})
        old_winner = m["winner"]
        first = not m["closed"]
        m.update(closed=True, pending=False, since=None)
        if gamma and winner:
            m["winner"] = winner
        if gamma and closed_ms is not None:
            m["closed_ms"] = int(closed_ms)
        for c, o in m["orders"].items():
            if o["state"] == "open":
                self._end(m, o, c, t, "market_closed")
        if m["q"] and (first or old_winner != m["winner"]):
            self._log(
                m, t, "market_closed", winner=m["winner"], closed_ms=m.get("closed_ms")
            )
        if m.get("outcome_conflict"):
            self._revoke_disputed(m, t)
            m["return_due"] = None
            return
        if (
            m["winner"]
            and m.get("closed_ms") is not None
            and any(o["settled_ns"] is None for o in m["orders"].values())
        ):
            release = m["closed_ms"] * 1_000_000
            self._clip_closed_fills(m, t, release)
            m["return_due"] = max(t, release)
            if m["return_due"] == t:
                self._pay(m, t)

    def _revoke_disputed(self, m, t):
        for c, o in m["orders"].items():
            # A contrary source can arrive after the Gamma payout. Reverse exactly its
            # ledger entry once. Later potentially capital-dependent orders remain traceable.
            if o["settled_ns"] is None:
                continue
            at = o["settled_ns"]
            prior = o["net"]
            paid = D(
                o.get(
                    "cash_paid",
                    o.get(
                        "cash_release_floor",
                        str(D(o["filled"]) if D(prior) > 0 else D(0)),
                    ),
                )
            )
            held = D(
                o.get(
                    "held_at_payment",
                    o.get("held_cost", str(D(o["filled"]) * CELLS[c][1])),
                )
            )
            if held == 0 and paid == 0:
                continue
            a = self.ac[c]
            if paid:
                a["reversed_payout_ns"] = min(a.get("reversed_payout_ns", at), at)
            self._cash(c, -paid, held)
            o.update(state="conflict", settled_ns=None, net=None, revoked_payout_ns=at)
            self._log(
                m,
                t,
                "payout_revoked",
                c,
                former_net=prior,
                former_paid=str(paid),
                restored_commitment=str(held),
            )

    def _clip_closed_fills(self, m, t, close):
        for c, o in m["orders"].items():
            # The venue can report formal closure after we have already received more trades.
            if o.get("adjusted_close") == close:
                continue
            o["adjusted_close"] = close
            o["placed_after_close"] = o["placed"] >= close
            if o["settled_ns"] is not None or D(o["filled"]) == 0:
                continue
            prints = [
                (at, D(json.loads(body)["fill"]))
                for at, body in self.db.execute(
                    "SELECT at_ns,body FROM audit WHERE cid=? AND cell=? AND kind='eligible_print'",
                    (m["cid"], c),
                )
            ]
            eligible = [
                (at, v)
                for at, v in prints
                if v > 0 and at <= close and not o["placed_after_close"]
            ]
            qty = sum((v for at, v in eligible), D(0))
            excess = D(o["filled"]) - qty
            if excess:
                if o["state"] != "censored" and "held_cost" not in o:
                    # A legacy ended order held exactly its pre-adjustment filled cost.
                    o["held_cost"] = str(D(o["filled"]) * CELLS[c][1])
                o["filled"] = str(qty)
                o["first_fill"] = min((at for at, v in eligible), default=None)
                self._log(
                    m,
                    t,
                    "late_official_close",
                    c,
                    closed_ns=close,
                    excluded_shares=str(excess),
                )

    def _pay(self, m, t):
        winner = m["winner"]
        closed_ms = m.get("closed_ms")
        m["return_due"] = None
        for c, o in m["orders"].items():
            if o["settled_ns"] is not None:
                continue
            _, p, _ = CELLS[c]
            qty = D(o["filled"])
            pays = qty if m["side"] == winner else D(0)
            pnl = pays - p * qty
            held = (
                BUDGET
                if o["state"] == "censored"
                else D(o.get("held_cost", str(p * qty)))
            )
            upper = self._upper_fill(o)
            if o.get("placed_after_close"):
                upper = D(0)
            safe = held + pnl if m["side"] == winner else held - p * upper
            o["cash_paid"] = str(safe)
            o["held_at_payment"] = str(held)
            self._cash(c, safe, -held)
            if o["unknown"]:
                o["cash_release_floor"] = str(safe)
            o["possible_fill_upper"] = str(upper)
            o.update(
                state="settled",
                settled_ns=t,
                net=str(pnl),
                official_closed_ms=closed_ms,
            )
            self._log(
                m,
                t,
                "settled",
                c,
                winner=winner,
                known_shares=str(qty),
                known_pnl=str(pnl),
                uncertain=o["unknown"],
                closed_ms=closed_ms,
            )

    @staticmethod
    def _mature(o, t):
        left = []
        for when, volume in o["drops"]:
            if when + NS <= t:
                removed = min(D(volume), D(o["ahead"]))
                o["ahead"] = str(D(o["ahead"]) - removed)
                o["estimated_removed"] = str(D(o["estimated_removed"]) + removed)
            else:
                left.append([when, volume])
        o["drops"] = left

    @staticmethod
    def _offset(rows, size):
        for row in rows:
            take = min(size, D(row[1]))
            row[1] = str(D(row[1]) - take)
            size -= take
            if not size:
                break
        rows[:] = [r for r in rows if D(r[1]) > 0]
        return size

    def _wire_tick(self, m, token, value, t, v):
        values = m.setdefault("tick_sources", {})
        valid = None
        try:
            if value is not None:
                tick = price(value)
                if tick and 10000 % tick == 0:
                    valid = tick
        except (ValueError, ArithmeticError):
            pass
        clocks = m.setdefault("tick_venue", {})
        for tok in [token] if token in m["tokens"] else m["tokens"]:
            if v is not None and clocks.get(tok) is not None and v < clocks[tok]:
                continue
            if v is not None:
                clocks[tok] = v
            values[tok] = valid
        m["ws_tick"] = True
        choices = set(values.values())
        conflict = len(choices - {None}) > 1
        if conflict and not m.get("tick_conflict"):
            self._log(m, t, "tick_conflict", ticks=dict(values), row=self.ordinal)
        m["tick_conflict"] = conflict
        m["tick"] = next(iter(choices)) if len(choices) == 1 else None

    def _book(self, m, e, t):
        tok = e.get("asset_id")
        if tok not in m["books"] or m["closed"]:
            return
        b = m["books"][tok]
        kind = e["kind"]
        v = venue_ms(e)
        if kind != "book" and not b["ready"]:
            return
        m["last_book"] = t
        snap = b.get("snapshot_venue")
        if v is not None and snap is not None and v < snap:
            return
        changes = b.setdefault("changes", {})
        old = {
            cell: b["bids"].get(str(int(p * 10000)), "0")
            for cell, (_, p, _) in CELLS.items()
            if cell in m["orders"] and m["side"] == tok
        }
        if kind == "book":
            if e.get("tick_size") is not None:
                self._wire_tick(m, tok, e["tick_size"], t, v)
            b.update(
                ready=True,
                bids=book_levels(e["bids"]),
                asks=book_levels(e["asks"]),
                snapshot_venue=v,
            )
            # A new snapshot can arrive after already delivered newer changes. Reapply only those.
            changes = {
                k: z
                for k, z in changes.items()
                if v is not None and z[0] is not None and z[0] > v
            }
            b["changes"] = changes
            for key, (_, sz) in changes.items():
                levels = b["bids"] if key[0] == "b" else b["asks"]
                if amount(sz):
                    levels[key[1:]] = sz
                else:
                    levels.pop(key[1:], None)
        elif kind == "price_change":
            if e["side"] not in ("BUY", "SELL"):
                raise ValueError("invalid level side")
            buy = e["side"] == "BUY"
            levels = b["bids"] if buy else b["asks"]
            px, sz = str(price(e["price"])), amount(e["size"])
            key = ("b" if buy else "a") + px
            prior = changes.get(key)
            if prior and v is not None and prior[0] is not None and v < prior[0]:
                return
            changes[key] = [v, str(sz)]
            if sz:
                levels[px] = str(sz)
            else:
                levels.pop(px, None)
        newest = b.get("venue")
        if v is None or newest is None or v >= newest:
            if kind != "best_bid_ask":
                b["bid"], b["ask"] = top(b)
            if e.get("best_bid") is not None:
                b["bid"] = price(e["best_bid"])
            if e.get("best_ask") is not None:
                b["ask"] = price(e["best_ask"])
            if v is not None:
                b["venue"] = v
        elif kind != "best_bid_ask":
            b["bid"], b["ask"] = top(b)
        m["last_book"] = t
        # A maximum-price quote on an otherwise known empty ask side cannot
        # cross either test price; an actual ask at 1.0000 stays in the book.
        if b["ready"] and not b["asks"] and b["ask"] == 10000:
            b["ask"] = None
        m["last_ref"] = b["last_ref"] = [self.segment, self.ordinal]
        if not all(x["ready"] for x in m["books"].values()):
            return
        high = [tok for tok, v in m["books"].items() if (v["bid"] or 0) >= 9800]
        side = high[0] if len(high) == 1 else None
        if m["high"] != side:
            m["since"] = t if side else None
            m["high"] = side
            m["left_open"] = not m["paired"] if side else False
        m["paired"] = True
        if m["side"] != tok:
            return
        for c, o in m["orders"].items():
            if o["state"] != "open":
                continue
            _, p, model = CELLS[c]
            if t > o["placed"] and (b["bid"] or 0) < 9500 and t + NS < o["end"]:
                o.update(end=t + NS, end_reason="bid_exit")
            if model != "estimated_cancels" or kind == "best_bid_ask":
                continue
            shrink = D(old[c]) - D(b["bids"].get(str(int(p * 10000)), "0"))
            if shrink > 0:
                o["credits"] = [r for r in o["credits"] if t - r[0] <= NS]
                rest = self._offset(o["credits"], shrink)
                if rest:
                    o["drops"].append([t, str(rest)])

    def _trade(self, m, e, t):
        if not m["side"] or m["closed"]:
            return
        tok = e.get("asset_id")
        if tok not in m["tokens"]:
            return
        if m["last_book"] is None or t - m["last_book"] > 600 * NS:
            for o in m["orders"].values():
                if o["state"] == "open" and t <= o["end"]:
                    o["frozen_later"] = True
        side = e.get("side")
        expected_side = "SELL" if tok == m["side"] else "BUY"
        if side in ("BUY", "SELL") and side != expected_side:
            return
        tick = price(e["price"]) if e.get("price") is not None else None
        level = (
            (tick if tok == m["side"] else 10000 - tick) if tick is not None else None
        )
        active = {
            c: o
            for c, o in m["orders"].items()
            if o["state"] == "open"
            and o["placed"] < t <= o["end"]
            and D(o["filled"]) < D(o["shares"])
            and (level is None or level <= int(CELLS[c][1] * 10000))
        }
        if not active:
            return
        if side not in ("BUY", "SELL") or e.get("size") is None or level is None:
            volume = amount(e["size"]) if e.get("size") is not None else None
            for c, o in active.items():
                self._ambiguous(m, c, o, t, volume, "incomplete_trade")
            return
        size = amount(e["size"])
        if not size:
            return
        # Use a bounded receive-time window. A transaction can contain several
        # executions; only the full price/size/token signature can identify a copy.
        v = venue_ms(e)
        key = encoded(
            [
                tok,
                side,
                tick,
                str(size.normalize()),
                v,
                e.get("trade_id"),
                e.get("transaction_hash"),
            ]
        )
        key = sha256(key.encode()).hexdigest()
        if v is not None or e.get("trade_id"):
            duplicate = (
                self.db.execute(
                    "INSERT OR IGNORE INTO accepted_print_keys VALUES(?,?)",
                    (m["cid"], key),
                ).rowcount
                == 0
            )
        else:
            m["dedup"] = [x for x in m["dedup"] if t - x[0] <= NS]
            duplicate = any(x[1] == key for x in m["dedup"])
            if not duplicate:
                m["dedup"].append([t, key])
        if duplicate:
            if not e.get("trade_id"):
                for c, o in active.items():
                    self._ambiguous(m, c, o, t, size, "ambiguous_same_token_trade")
            return
        m["mirror"] = [x for x in m["mirror"] if t - x[0] <= NS]
        for i, entry in enumerate(m["mirror"]):
            if entry[1] != tok and entry[2] == level and D(entry[3]) == size:
                m["mirror"].pop(i)
                return
        m["mirror"].append([t, tok, level, str(size)])
        for c, o in active.items():
            _, p, model = CELLS[c]
            if model == "estimated_cancels":
                pending = self._offset(o["drops"], size)
                o["credits"] = [r for r in o["credits"] if t - r[0] <= NS]
                if pending:
                    o["credits"].append([t, str(pending)])
            ahead = D(o["ahead"])
            eaten = min(ahead, size)
            o["ahead"] = str(ahead - eaten)
            avail = min(D(o["shares"]) - D(o["filled"]), size - eaten)
            self._log(
                m,
                t,
                "eligible_print",
                c,
                side=side,
                token=tok,
                level=level,
                volume=str(size),
                ahead_before=str(ahead),
                fill=str(avail),
                row=self.ordinal,
                venue_ms=v,
            )
            if avail:
                if o["first_fill"] is None:
                    o["first_fill"] = t
                o["filled"] = str(D(o["filled"]) + avail)

    def _market(self, cid, e, t):
        tokens = e["tokens"]
        if len(tokens) != 2 or len(set(tokens)) != 2:
            raise ValueError("invalid token pair")
        sport = e.get("sport") or e.get("family")
        if sport not in SPORT_MIN:
            family = str(e.get("family") or "")
            sport = next(
                (
                    k
                    for k in SPORT_MIN
                    if family.startswith(k + "-") or family == "esports-" + k + "-ml"
                ),
                None,
            )
        if sport not in SPORT_MIN:
            raise ValueError("unsupported postgame sport")
        start = int(e.get("game_start_ms") or e["start_ms"])
        if cid not in self.ms:
            self.ms[cid] = dict(
                cid=cid,
                tokens=tokens,
                game=e.get("event_id") or e.get("event_slug"),
                family=e.get("family") or sport,
                sport=sport,
                eligible_ns=(start + 60000 * SPORT_MIN[sport]) * 1_000_000,
                minimum=str(e.get("min_order_size") or 5),
                tick=None,
                books={k: clean_book() for k in tokens},
                high=None,
                since=None,
                paired=False,
                left_open=False,
                last_book=None,
                q=None,
                side=None,
                alive=None,
                pending=False,
                orders={},
                skips={},
                winner=None,
                closed=False,
                dedup=[],
                mirror=[],
            )
        m = self.ms[cid]
        if m["tokens"] != tokens:
            raise ValueError("token pair changed")
        if not m["q"]:
            m["eligible_ns"] = (start + 60000 * SPORT_MIN[sport]) * 1_000_000
        observed = int(e.get("source_received_ms") or t // 1_000_000) * 1_000_000
        if (
            e.get("tick_size")
            and not m.get("ws_tick")
            and observed >= m.get("gap_ns", 0)
        ):
            m["tick"] = price(e["tick_size"])
        if e.get("closed") or e.get("resolved") or e.get("winner_token"):
            self._resolve(m, t, e.get("winner_token"), e.get("closed_ms"))

    def _apply(self, e, t):
        kind = e["kind"]
        cid = e.get("condition_id") or e.get("cid")
        if kind == "gap":
            for k in [cid] if cid else list(self.ms):
                if (
                    k in self.ms
                    and not self.ms[k]["closed"]
                    and (
                        self.ms[k]["pending"]
                        or self.ms[k]["orders"]
                        or any(v["ready"] for v in self.ms[k]["books"].values())
                    )
                ):
                    self._censor(self.ms[k], t, e.get("reason") or "capture_gap")
                    self.ms[k]["paired"] = False
                    self.dirty.add(k)
                    self._schedule(k)
            return
        if kind in ("heartbeat", "subscription", "connected"):
            return
        if kind == "market":
            self._market(cid, e, t)
        elif cid not in self.ms:
            return
        elif kind in ("book", "price_change", "best_bid_ask"):
            self._book(self.ms[cid], e, t)
        elif kind == "last_trade_price":
            self._trade(self.ms[cid], e, t)
        elif kind == "tick_size_change":
            self._wire_tick(
                self.ms[cid], e.get("asset_id"), e.get("new_tick_size"), t, venue_ms(e)
            )
        elif kind in ("settlement", "market_resolved"):
            self._resolve(
                self.ms[cid],
                t,
                e.get("winner_token") or e.get("winning_asset_id"),
                e.get("closed_ms"),
                gamma=kind == "settlement",
            )
        else:
            raise ValueError("unknown paper event " + kind)
        self.dirty.add(cid)
        self._schedule(cid)

    def process_segment(self, segment_id, events, *, end_ns=None):
        """Events are in wire receipt order. An end watermark must have confirmed coverage."""
        digest = sha256()
        # Stream the original canonical JSON representation for compatibility with old seals.
        digest.update(b"[[")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.db.execute(
                "SELECT sha FROM segments WHERE id=?", (segment_id,)
            ).fetchone()
            # Another service could have committed after this instance was constructed.
            row = self.db.execute("SELECT v FROM meta WHERE k='through'").fetchone()
            if row and int(row[0]) != self.through:
                self._load()
            self.segment = segment_id
            try:
                for self.ordinal, e in enumerate(events):
                    if self.ordinal:
                        digest.update(b",")
                    digest.update(encoded(e).encode())
                    if old:
                        continue
                    t = int(e["recv_ns"])
                    if t < self.through:
                        raise ValueError("out-of-order segment receipt")
                    if self.started is None:
                        self.started = t
                    if e["kind"] == "gap":
                        low = self.advance_before_receipt(e, t)
                        self._apply(e, low)
                        self._advance(t, False)
                    else:
                        self._advance(t, False)
                        self._apply(e, t)
                    self.through = t
                digest.update(b"]," + encoded(end_ns).encode() + b"]")
                if old:
                    if old[0] != digest.hexdigest():
                        raise ValueError("segment identity reused for changed data")
                    return False
                if end_ns is not None:
                    if end_ns < self.through:
                        raise ValueError("invalid segment watermark")
                    self._advance(end_ns, True)
                    self.through = end_ns
                for cid in self.dirty:
                    self.db.execute(
                        "INSERT OR REPLACE INTO markets VALUES(?,?)",
                        (cid, encoded(self.ms[cid])),
                    )
                for k, v in (
                    ("accounts", self.ac),
                    ("started", self.started),
                    ("through", self.through),
                ):
                    self.db.execute(
                        "INSERT OR REPLACE INTO meta VALUES(?,?)", (k, encoded(v))
                    )
                self.db.execute(
                    "INSERT INTO segments VALUES(?,?,?)",
                    (segment_id, digest.hexdigest(), self.through),
                )
                self.dirty.clear()
            except BaseException:
                self.db.rollback()
                self._load()
                raise
        return True

    def watched(self):
        return sorted(
            m["cid"]
            for m in self.ms.values()
            if m["pending"]
            or any(
                o["state"] in ("open", "censored", "conflict")
                or (o["state"] == "ended" and D(o["filled"]) > 0)
                for o in m["orders"].values()
            )
        )

    def loss_exhibits(self):
        """Book at placement, eligible prints, end and settlement with sealed-segment coordinates."""
        out = []
        for m in self.ms.values():
            conflict = bool(m.get("outcome_conflict"))
            if not conflict and (not m["winner"] or m["winner"] == m["side"]):
                continue
            for cell, order in m["orders"].items():
                if D(order["filled"]) <= 0:
                    continue
                trail = [
                    dict(at_ns=t, kind=k, segment=seg, **json.loads(raw))
                    for t, k, seg, raw in self.db.execute(
                        "SELECT at_ns,kind,segment,body FROM audit WHERE cid=? AND (cell=? OR cell IS NULL) ORDER BY seq",
                        (m["cid"], cell),
                    )
                ]
                out.append(
                    dict(
                        cid=m["cid"],
                        game=m["game"],
                        cell=cell,
                        side=m["side"],
                        winner=None if conflict else m["winner"],
                        classification="outcome_conflict_pending"
                        if conflict
                        else "losing_fill",
                        gamma_winner=m["winner"],
                        ws_winner=m.get("ws_winner"),
                        order=order,
                        evidence=trail,
                    )
                )
        return out

    def summary(self):
        days = (
            (self.through - self.started) / (86400 * NS)
            if self.started is not None
            else 0
        )
        cells = {}
        for c in CELLS:
            oo = [o for m in self.ms.values() if (o := m["orders"].get(c))]
            filled = [o for o in oo if D(o["filled"]) > 0]
            paid = [o for o in filled if o["settled_ns"] is not None]
            cash = self.ac[c]
            reversal = cash.get("reversed_payout_ns")
            dependent = [
                o for o in oo if reversal is not None and o["placed"] >= reversal
            ]
            net = sum((D(o["net"]) for o in paid), D(0))

            def quant(vals):
                return {
                    "median": median(vals) if vals else None,
                    "p90": sorted(vals)[(9 * len(vals) + 9) // 10 - 1]
                    if vals
                    else None,
                    "n": len(vals),
                }

            cells[c] = dict(
                orders=len(oo),
                filled_orders=len(filled),
                settled_filled=len(paid),
                losses=sum(D(o["net"]) < 0 for o in paid),
                ambiguous_prints=sum(o.get("uncertain_prints", 0) for o in oo),
                uncertain=sum(o["unknown"] for o in oo),
                unknown_outcome_filled=sum(
                    o["settled_ns"] is None and not m["winner"]
                    for m in self.ms.values()
                    if (o := m["orders"].get(c)) and D(o["filled"]) > 0
                ),
                settlement_incomplete=sum(
                    o["state"] in ("ended", "censored", "conflict")
                    and D(o["filled"]) > 0
                    and o["settled_ns"] is None
                    for o in oo
                ),
                invalidated_by_official_close=sum(
                    bool(o.get("placed_after_close")) for o in oo
                ),
                frozen_later=sum(o["frozen_later"] for o in oo),
                unfilled_release_seconds=quant(
                    [
                        (o["release_ns"] - o["placed"]) / NS
                        for o in oo
                        if o["release_ns"] is not None
                    ]
                ),
                open_orders=sum(o["state"] == "open" for o in oo),
                settled_net_usd=str(net),
                settled_amounts_exact=not any(
                    o["unknown"] or o["state"] == "conflict" for o in oo
                )
                and not dependent,
                capital_sequence_uncertain=bool(dependent),
                possibly_capital_dependent_orders=len(dependent),
                reversed_payout_ns=reversal,
                outcome_conflicts=sum(
                    bool(m.get("outcome_conflict"))
                    for m in self.ms.values()
                    if c in m["orders"]
                ),
                observed_net_usd_per_calendar_day=float(net) / days if days else None,
                realized_cost_usd=str(
                    sum((D(o["filled"]) * CELLS[c][1] for o in paid), D(0))
                ),
                free_cash_floor_usd=str(max(D(0), D(cash["cash"]))),
                quarantine_deficit_usd=str(max(D(0), -D(cash["cash"]))),
                peak_committed_usd=cash["peak"],
                committed_usd=cash["committed"],
                queue_ahead_shares=quant([float(o["initial_ahead"]) for o in oo]),
                first_fill_seconds=quant(
                    [(o["first_fill"] - o["placed"]) / NS for o in filled]
                ),
                official_close_minus_placement_seconds=quant(
                    [
                        (o["official_closed_ms"] * 1_000_000 - o["placed"]) / NS
                        for o in paid
                        if o.get("official_closed_ms") is not None
                    ]
                ),
                observed_capital_release_minus_placement_seconds=quant(
                    [(o["settled_ns"] - o["placed"]) / NS for o in paid]
                ),
                filled_capital_return_seconds=quant(
                    [(o["settled_ns"] - o["placed"]) / NS for o in paid]
                ),
                skips=dict(
                    Counter(m["skips"][c] for m in self.ms.values() if c in m["skips"])
                ),
            )
        return dict(
            left_open_signals=sum(
                bool(m["q"] and m.get("signal_left_open", m["left_open"]))
                for m in self.ms.values()
            ),
            stale_signals=sum(m["alive"] is False for m in self.ms.values()),
            admission_deadline_ns=self.deadline,
            through_ns=self.through,
            started_ns=self.started,
            markets=len(self.ms),
            signals=sum(m["q"] is not None for m in self.ms.values()),
            alive_signals=sum(m["alive"] is True for m in self.ms.values()),
            cells=cells,
            watched=self.watched(),
            observed_calendar_days=days,
        )
