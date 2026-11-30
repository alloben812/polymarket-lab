"""Receipt-time paper FAK evaluation for forward-tests 1.3. No network, credentials or orders."""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import json
import sqlite3
import zlib

from pmlab.fees import taker_fee
from latency.forward_paper.rules import VERSION


D = Decimal


def number(value):
    n = D(str(value))
    if not n.is_finite():
        raise ValueError("nonfinite value")
    return n


def in_window(m, t, candidate):
    lead = m["lead"]
    if not m["eligible"]:
        return False
    if lead == 1:
        if (
            candidate is None
            or candidate["t0"] * 1000 != m["start_ms"]
            or candidate["t_d"] != t
        ):
            return False
        return (
            m["start_ms"] + 240_000 <= (candidate["s"] + 1) * 1000 <= m["end_ms"] - 2000
            and t < m["end_ms"]
        )
    if lead == 2:
        return m["start_ms"] - 21_600_000 <= t <= m["start_ms"] - 300_000
    return lead == 3 and m["end_ms"] - 3_600_000 <= t < m["end_ms"]


def normalize(m, books, timestamp):
    """Preserve all depth for execution; the decision records only its top ten."""
    if not books:
        raise ValueError("book_unavailable")
    clean = {}
    for token in m["tokens"].values():
        raw = books.get(token)
        if not raw or raw.get("received_ms", timestamp) > timestamp:
            raise ValueError("book_missing_or_after_target")
        sides = {}
        for side in ("bids", "asks"):
            levels = []
            for pair in raw[side]:
                price, size = (
                    (pair["price"], pair["size"]) if isinstance(pair, dict) else pair
                )
                p, q = number(price), number(size)
                if not 0 <= p <= 1 or q <= 0:
                    raise ValueError("invalid_book_level")
                levels.append((p, q))
            if len({p for p, q in levels}) != len(levels):
                raise ValueError("duplicate_book_level")
            sides[side] = sorted(levels, reverse=side == "bids")
        if (
            sides["bids"]
            and sides["asks"]
            and sides["bids"][0][0] > sides["asks"][0][0]
        ):
            raise ValueError("crossed_book")
        clean[token] = sides
    return clean


def top10(depth):
    return {
        token: {
            side: [[str(p), str(size)] for p, size in levels[:10]]
            for side, levels in book.items()
        }
        for token, book in depth.items()
    }


def signal(m, depth, candidate):
    lead = m["lead"]
    if lead == 3:
        tops = {
            token: (b["bids"][0][0] + b["asks"][0][0])
            for token, b in depth.items()
            if b["bids"] and b["asks"]
        }
        if len(tops) != 2 or len(set(tops.values())) != 2:
            return {"status": "unavailable_midpoint", "token": None}
        token = max(tops, key=tops.get)
    else:
        token = m["tokens"][candidate["side"] if lead == 1 else "No"]
    book = depth[token]
    ask, size = book["asks"][0] if book["asks"] else (None, None)
    bid = book["bids"][0][0] if book["bids"] else None
    limit = (
        ask if lead == 3 else (number(candidate["limit"]) if lead == 1 else D(".95"))
    )
    in_price = (
        (D(".95") <= ask < D(".98"))
        if lead == 3 and ask is not None
        else (ask is not None and D(".50") <= ask <= limit)
    )
    status = "trigger" if in_price else "not_by_price"
    if lead == 3 and in_price:
        if ask * size < 10:
            status = "insufficient_size"
        elif bid < ask - D(".03"):
            status = "not_by_book"
    return {
        "status": status,
        "token": token,
        "ask_at_trigger": str(ask) if ask is not None else None,
        "ask_size_usd_at_trigger": str(ask * size) if size is not None else None,
        "bid_at_trigger": str(bid) if bid is not None else None,
        "limit": str(limit) if limit is not None else None,
    }


def execution(asks, limit, minimum, rate):
    levels = []
    principal = shares = fee = D(0)
    for p, qty in asks:
        if p > limit or principal >= 10:
            break
        if p <= 0:
            raise ValueError("zero_ask")
        take = min(qty, (10 - principal) / p)
        levels.append([str(p), str(take)])
        principal += p * take
        shares += take
        fee += D(str(taker_fee(float(take), float(p), float(rate))))
    if shares < minimum:
        return {
            "status": "below_min" if shares else "missed",
            "available_shares": str(shares),
            "shares": "0",
            "avg_px": None,
            "cost_usd": "0",
            "fee_usd": "0",
            "fill_levels": [],
        }
    return {
        "status": "filled",
        "shares": str(shares),
        "avg_px": str(principal / shares),
        "fee_usd": str(fee),
        "cost_usd": str(principal + fee),
        "fill_levels": levels,
    }


class Engine:
    """Durable outbox; emit(row) must deduplicate stable row ids on crash recovery."""

    def __init__(self, sqlite_path, emit):
        self.db = sqlite3.connect(sqlite_path, timeout=15)
        self.emit = emit
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS paper_state (key TEXT PRIMARY KEY, phase TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS paper_pending
                (key TEXT PRIMARY KEY, target INTEGER, market TEXT, row TEXT);
            CREATE TABLE IF NOT EXISTS paper_seen (id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS paper_records (id TEXT PRIMARY KEY, td INTEGER, body BLOB);
            CREATE INDEX IF NOT EXISTS paper_records_td ON paper_records(td);
            CREATE TABLE IF NOT EXISTS paper_outbox (id TEXT PRIMARY KEY, row TEXT);
        """)

    def _queue(self, row):
        if row.get("type") == "gap" and row.get("lane") != "paper":
            row["type"] = "paper_delay_gap"
        self.db.execute(
            "INSERT INTO paper_records VALUES (?,?,?)",
            (row["id"], row["t_d"], zlib.compress(json.dumps(row).encode(), 1)),
        )
        self.db.execute(
            "INSERT INTO paper_outbox VALUES (?,?)", (row["id"], json.dumps(row))
        )

    def flush(self):
        for rid, raw in self.db.execute(
            "SELECT id,row FROM paper_outbox ORDER BY rowid"
        ).fetchall():
            self.emit(json.loads(raw))
            with self.db:
                self.db.execute("DELETE FROM paper_outbox WHERE id=?", (rid,))

    def _phase(self, key, value):
        self.db.execute(
            "INSERT INTO paper_state VALUES (?,?) ON CONFLICT(key) DO UPDATE SET phase=excluded.phase",
            (key, value),
        )

    def pending(self):
        return [
            (json.loads(m), t)
            for m, t in self.db.execute(
                "SELECT market,target FROM paper_pending ORDER BY target"
            )
        ]

    def offer(self, market, books, td_ms, candidate=None, delta_s=2.0):
        m, t, lead = market, td_ms, market["lead"]
        if not in_window(m, t, candidate):
            return
        period = m.get("study_period", "preliminary")
        if period != "preliminary":
            prefix, separator, day0 = period.partition("-")
            if (
                prefix != "formal"
                or not separator
                or not day0.isascii()
                or not day0.isdecimal()
                or not (0 <= int(day0) <= t)
            ):
                raise ValueError("invalid study period for decision time")
        delta = number(delta_s)
        if (lead == 1 and delta < 1) or (lead != 1 and delta != 2):
            raise ValueError("invalid lead delay")
        lanes = [("paper", delta)]
        if lead == 1:
            lanes.extend([("lag_0.5s", D(".5")), ("lag_2s", D(2))])
        primary = None
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            for lane, lag in lanes:
                key = f"{lead}/{m['condition_id']}/{lane}"
                if period != "preliminary":
                    key = f"{period}/{key}"
                phase = self.db.execute(
                    "SELECT phase FROM paper_state WHERE key=?", (key,)
                ).fetchone()
                if phase and phase[0] in ("pending", "done", "censored"):
                    continue
                rid = f"{key}/{t}" + (f"/{candidate['s']}" if lead == 1 else "")
                if not self.db.execute(
                    "INSERT OR IGNORE INTO paper_seen VALUES (?)", (rid,)
                ).rowcount:
                    continue
                row = {
                    "type": "decision" if lane == "paper" else "paper_delay_diagnostic",
                    "stage": "paper" if lane == "paper" else "diagnostic",
                    "lane": lane,
                    "study_period": period,
                    "id": rid,
                    "file_version": VERSION,
                    "epoch": 0,
                    "lead": lead,
                    "t_d": t,
                    "day_utc": datetime.fromtimestamp(t / 1000, timezone.utc)
                    .date()
                    .isoformat(),
                    "market": m["condition_id"],
                    "slug": m["slug"],
                    "event_slug": m["event"],
                    "tokens": m["tokens"],
                    "cluster": m["cluster"],
                    "source": "binance_trade_second" if lead == 1 else "book_poll",
                    "end_ms": m["end_ms"],
                    "event_start_ms": m["start_ms"],
                    "delta_s": float(lag),
                    "fee_rate": str(m["rules"]["feeSchedule"]["rate"]),
                    "ticket_usd": "10",
                    "inputs": candidate or {},
                }
                try:
                    depth = normalize(m, books, t)
                    row["books"] = top10(depth)
                    row.update(signal(m, depth, candidate))
                except (ValueError, KeyError, InvalidOperation) as error:
                    row.update(
                        type="gap",
                        stream="book",
                        start_ms=t,
                        end_ms=t,
                        ts_ms=t,
                        reason=str(error),
                    )
                    self._queue(row)
                    continue
                status = row["status"]
                if status != "trigger":
                    if (
                        lead == 3
                        and phase
                        and phase[0] == "retry"
                        and status == "not_by_price"
                        and row["ask_at_trigger"] is not None
                    ):
                        self._phase(key, "done")
                        row["reason"] = "ask_left_range_after_trigger"
                    if status not in ("not_by_price", "not_by_book"):
                        row["type"] = "paper_observation"
                    self._queue(row)
                    continue
                target = t + int((lag * 1000).to_integral_value(rounding=ROUND_CEILING))
                self.db.execute(
                    "INSERT INTO paper_pending VALUES(?,?,?,?)",
                    (key, target, json.dumps(m), json.dumps(row)),
                )
                self._phase(key, "pending")
                if lane == "paper":
                    primary = target
        self.flush()
        return primary

    def settle_due(self, now_ms, get_books_at_target):
        count = 0
        due = self.db.execute(
            "SELECT key FROM paper_pending WHERE target<=? ORDER BY target,key",
            (now_ms,),
        ).fetchall()
        for (key,) in due:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                pending = self.db.execute(
                    "SELECT market,target,row FROM paper_pending WHERE key=?", (key,)
                ).fetchone()
                if not pending:
                    continue
                raw, target, body = pending
                m, row = json.loads(raw), json.loads(body)
                row.setdefault("study_period", "preliminary")
                books = get_books_at_target(m, target)
                try:
                    depth = normalize(m, books, target)
                    token = row["token"]
                    minimum = books[token].get("min_order_size") or m.get(
                        "min_order_sizes", {}
                    ).get(token)
                    if minimum is None or number(minimum) <= 0:
                        raise ValueError("missing_clob_min_order_size")
                    row.update(
                        books_at_execution=top10(depth),
                        min_order_size=str(minimum),
                        execution_ms=target,
                    )
                    row.update(
                        execution(
                            depth[token]["asks"],
                            number(row["limit"]),
                            number(minimum),
                            number(row["fee_rate"]),
                        )
                    )
                    phase = (
                        "done"
                        if row["status"] == "filled" or m["lead"] == 2
                        else "retry"
                    )
                except (KeyError, ValueError, InvalidOperation) as error:
                    row.update(
                        type="gap",
                        status="unmeasured",
                        reason=str(error),
                        stream="book",
                        start_ms=target,
                        end_ms=target,
                        ts_ms=target,
                    )
                    phase = "censored"
                self._phase(key, phase)
                self.db.execute("DELETE FROM paper_pending WHERE key=?", (key,))
                self._queue(row)
                count += 1
        self.flush()
        return count
