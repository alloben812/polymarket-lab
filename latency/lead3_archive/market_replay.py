"""One causal book, five separate UTC polling grids and a single ticket per grid."""

from collections import Counter
from decimal import Decimal as D
from datetime import datetime, UTC
import gzip
from hashlib import sha256
import json
import os
import tempfile

from latency.forward_paper.engine import execution, signal, top10
from latency.run import write_json
from .net import DATA, protect

HOUR = 3_600_000


def ordered(row):
    return row["received_ms"], row["sequence"], row["row_ordinal"]


def amount(x):
    v = D(str(x))
    if not v.is_finite():
        raise ValueError("non-finite archive level")
    return v


class CausalBook:
    def __init__(self, primary, complement):
        self.primary, self.complement = primary, complement
        self.bids = {}
        self.asks = {}
        self.initial = False
        self.resolved = False
        self.native = None
        self.official_bbo = None
        self.openings = Counter()
        self._depth = None

    def apply(self, row):
        kind = row["event_type"]
        if row.get("complementary"):
            if self.native is None:
                self.native = CausalBook(self.complement, self.primary)
            if not self.native.initial and self.initial and kind == "price_change":
                self.native.bids = {1 - p: q for p, q in self.asks.items()}
                self.native.asks = {1 - p: q for p, q in self.bids.items()}
                self.native.initial = True
            self.native.apply(dict(row, complementary=False, mirror_dropped=False))
            self._depth = None
            return
        if (
            self.native is not None
            and row.get("mirror_dropped")
            and kind in ("book", "price_change", "best_bid_ask")
        ):
            twin = dict(row, mirror_dropped=False)
            if kind == "book":
                for dst, src in [("bids", "asks"), ("asks", "bids")]:
                    twin[dst] = (
                        [
                            {"price": 1 - amount(x["price"]), "size": x["size"]}
                            for x in row[src]
                        ]
                        if row.get(src) is not None
                        else None
                    )
            elif kind == "price_change":
                twin["side"] = {"BUY": "SELL", "SELL": "BUY"}[row["side"].upper()]
                twin["price"] = 1 - amount(row["price"])
            else:
                twin["best_bid"] = (
                    1 - amount(row["best_ask"])
                    if row.get("best_ask") is not None
                    else None
                )
                twin["best_ask"] = (
                    1 - amount(row["best_bid"])
                    if row.get("best_bid") is not None
                    else None
                )
            self.native.apply(twin)
            self._depth = None
        if kind == "opening":
            if not row["safe"] or row.get("bids") is None or row.get("asks") is None:
                self.openings["unproven"] += 1
                return
            if self.initial:
                expected = {
                    k: {
                        amount(x["price"]): amount(x["size"])
                        for x in row[k]
                        if amount(x["size"])
                    }
                    for k in ("bids", "asks")
                }
                match = expected["bids"] == self.bids and expected["asks"] == self.asks
                self.openings["verified_equal" if match else "conflict"] += 1
                return
            self.apply(dict(row, event_type="book"))
            self.openings["causal_seed"] += 1
            return
        if kind == "gap":
            self.native = None
            self.initial = False
            self.official_bbo = None
            self._depth = None
            return
        if kind == "market_resolved":
            self.resolved = True
            return
        if kind == "best_bid_ask":
            self.official_bbo = (
                (amount(row["best_bid"]), amount(row["best_ask"]))
                if row["best_bid"] is not None and row["best_ask"] is not None
                else None
            )
            return
        if kind == "book":
            if any(row.get(s) is None for s in ("bids", "asks")):
                self.initial = False
                self._depth = None
                return
            for name in ("bids", "asks"):
                levels = {}
                for lv in row[name]:
                    p, q = amount(lv["price"]), amount(lv["size"])
                    if p in levels or not 0 <= p <= 1 or q < 0:
                        raise ValueError("invalid full book")
                    if q:
                        levels[p] = q
                setattr(self, name, levels)
            self.initial = True
            self._depth = None
        elif kind == "price_change" and self.initial:
            side = str(row["side"]).upper()
            if side not in ("BUY", "SELL"):
                raise ValueError("unknown change side")
            side_map = self.bids if side == "BUY" else self.asks
            p, q = amount(row["price"]), amount(row["size"])
            if not 0 <= p <= 1 or q < 0:
                raise ValueError("invalid change")
            if q:
                side_map[p] = q
            else:
                side_map.pop(p, None)
            self._depth = None

    def depth(self):
        if not self.initial or not self.primary:
            return None
        if self._depth is None:
            b = sorted(self.bids.items(), reverse=True)
            a = sorted(self.asks.items())
            if b and a and b[0][0] > a[0][0]:
                return None
            self._depth = {
                self.primary: {"bids": b, "asks": a},
                self.complement: {
                    "bids": [(1 - p, q) for p, q in a],
                    "asks": [(1 - p, q) for p, q in b],
                },
            }
            if self.native is not None and self.native.initial:
                native = self.native.depth()
                if native is None:
                    self._depth = None
                    return None
                self._depth[self.complement] = native[self.complement]
        return self._depth

    def bbo_match(self):
        depth = self.depth()
        if not depth or not self.official_bbo:
            return None
        top = depth[self.primary]
        if not top["bids"] or not top["asks"]:
            return None
        match = self.official_bbo == (top["bids"][0][0], top["asks"][0][0])
        if self.native is not None and self.native.official_bbo is not None:
            alt = depth[self.complement]
            if not alt["bids"] or not alt["asks"]:
                return None
            match = match and self.native.official_bbo == (
                alt["bids"][0][0],
                alt["asks"][0][0],
            )
        return match


def family(m):
    slug = m["slug"]
    if "up-or-down" in slug or "updown" in slug or set(m["outcomes"]) == {"Up", "Down"}:
        return "up_down_24h"
    if "-reach-" in slug or "-dip-to-" in slug:
        return "daily_hit"
    return "between" if "-between-" in slug else "above"


class Grid:
    def __init__(self):
        self.retry = False
        self.done = False
        self.pending = None
        self.rows = []
        self.unmeasured = 0
        self.bbo = Counter()
        self.states = Counter()

    def record(self, td, status, fields=None):
        self.states[status] += 1
        if fields is not None:
            self.rows.append({"t_d": td, "status": status, **fields})
        elif (
            self.rows
            and isinstance(self.rows[-1], list)
            and self.rows[-1][1] == status
            and self.rows[-1][0] + self.rows[-1][2] * 5000 == td
        ):
            self.rows[-1][2] += 1
        else:
            self.rows.append([td, status, 1])

    def offer(self, t, book):
        depth = book.depth()
        if not depth:
            self.unmeasured += 1
            self.record(t, "unmeasured")
            return
        decision = signal({"lead": 3}, depth, {})
        state = decision["status"]
        if state != "trigger":
            if (
                state == "not_by_price"
                and self.retry
                and decision.get("ask_at_trigger") is not None
            ):
                self.done = True
            self.record(t, state)
            return
        match = book.bbo_match()
        self.bbo[
            "missing" if match is None else "matched" if match else "mismatch"
        ] += 1
        self.pending = dict(t_d=t, books=top10(depth), bbo_match=match, **decision)

    def fill(self, book, m):
        row = self.pending
        self.pending = None
        depth = book.depth()
        if book.resolved:
            result = {
                "status": "missed",
                "shares": "0",
                "cost_usd": "0",
                "reason": "archive_market_resolved",
            }
        elif depth is None:
            self.done = True
            self.unmeasured += 1
            self.record(row["t_d"], "unmeasured")
            return
        else:
            asks = depth[row["token"]]["asks"]
            limit = D(row["limit"])
            result = execution(asks, limit, D(m["min_size"]), D(".01"))
            if (
                m.get("actual_fee") is not None
                and D(str(m["actual_fee"])) != D(".01")
                and result["status"] == "filled"
            ):
                result["cost_usd_gamma_rate"] = execution(
                    asks, limit, D(m["min_size"]), D(str(m["actual_fee"]))
                )["cost_usd"]
        status = result.pop("status")
        who = m["outcomes"][m["tokens"].index(row["token"])]
        row["won"] = (m["winner"] == who) if m["winner"] is not None else None
        row.pop("status")
        td = row.pop("t_d")
        self.record(td, status, {**row, **result})
        self.done = status == "filled" or book.resolved
        self.retry = not self.done

    def export(self):
        return dict(
            rows=self.rows,
            unmeasured=self.unmeasured,
            bbo=dict(self.bbo),
            counts=dict(self.states),
        )


def run_market(m, primary, rows, missing_hours):
    other = next((x for x in m["tokens"] if x != primary), None)
    book = CausalBook(primary, other)
    gap_stamps = [
        int(datetime.fromisoformat(h).replace(tzinfo=UTC).timestamp() * 1000)
        for h in missing_hours
    ]
    gap_rows = [
        dict(event_type="gap", received_ms=t, sequence=-3, row_ordinal=-3)
        for t in gap_stamps
    ]
    ordered_rows = sorted([*rows, *gap_rows], key=ordered)
    if any(ordered(a) == ordered(b) for a, b in zip(ordered_rows, ordered_rows[1:])):
        raise ValueError("duplicate archive receipt key")
    grids = [Grid() for _ in range(5)]
    begin = m["end_ms"] - HOUR
    end = m["close_ms"]
    index = 0
    for t in range((begin + 999) // 1000 * 1000, end + 2000, 1000):
        if t % 60000 == 0:
            protect()
        while index < len(ordered_rows) and ordered_rows[index]["received_ms"] <= t:
            row = ordered_rows[index]
            if row["event_type"] == "gap":
                for grid in grids:
                    if grid.pending:
                        grid.record(grid.pending["t_d"], "unmeasured")
                        grid.unmeasured += 1
                        grid.pending = None
                        grid.done = True
            book.apply(row)
            index += 1
        at_fill = grids[(t // 1000 - 2) % 5]
        if at_fill.pending and at_fill.pending["t_d"] + 2000 == t:
            if t >= end:
                book.resolved = True
            at_fill.fill(book, m)
        if t >= end or book.resolved:
            if not any(g.pending for g in grids):
                break
            continue
        g = grids[(t // 1000) % 5]
        if not g.done:
            g.offer(t, book)
        if all(g.done for g in grids):
            break
    return dict(
        market={**m, "market_type": family(m)},
        canonical=primary,
        rows_read=len(rows),
        missing_hours=missing_hours,
        opening_evidence=dict(book.openings),
        grids=[g.export() for g in grids],
    )


def save_day(day, outputs, manifest, excluded, errors, source, bounds):
    target = DATA / "days"
    dest = target / f"{day}.decisions.jsonl.gz"
    with tempfile.NamedTemporaryFile(dir=target, suffix=".tmp", delete=False) as f:
        tmp = f.name
        with gzip.GzipFile(fileobj=f, mode="wb", mtime=0, filename="") as zipped:
            for item in outputs:
                zipped.write(
                    (
                        json.dumps(item, separators=(",", ":"), sort_keys=True) + "\n"
                    ).encode()
                )
    os.replace(tmp, dest)
    summary = dict(
        source=source,
        published_bounds=bounds,
        day=str(day),
        markets=len(outputs),
        observations=sum(o["rows_read"] for o in outputs),
        excluded=excluded,
        sealed_hours=manifest,
        unavailable_hours=errors,
        decision_file=dest.name,
        decision_sha256=sha256(dest.read_bytes()).hexdigest(),
        unresolved=[
            o["market"]["slug"] for o in outputs if o["market"].get("winner") is None
        ],
        no_archive_rows=[o["market"]["slug"] for o in outputs if not o["rows_read"]],
        no_canonical=[o["market"]["slug"] for o in outputs if not o["canonical"]],
    )
    summary["grids"] = []
    for i in range(5):
        counts = Counter()
        bbo = Counter()
        unknown = 0
        for o in outputs:
            g = o["grids"][i]
            counts.update(g["counts"])
            bbo.update(g["bbo"])
            unknown += g["unmeasured"]
        summary["grids"].append(
            dict(shift_s=i, counts=dict(counts), bbo=dict(bbo), unmeasured=unknown)
        )
    opens = Counter()
    for o in outputs:
        opens.update(o["opening_evidence"])
    summary["opening_evidence"] = dict(opens)
    write_json(target / f"{day}.json", summary)
