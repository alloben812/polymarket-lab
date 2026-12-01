"""Offline size experiment. Does not change a recorder or write study files."""

from collections import Counter
from decimal import Decimal
from .recorder import Depth, Universe

CASH = Decimal(50)
LIMIT = Decimal("0.95")


def cap(levels):
    if levels is None:
        return None
    result = []
    for side in ("bids", "asks"):
        left = CASH
        kept = {}
        for ix, (p, z) in enumerate(levels[side]):
            price = Decimal(p) if side == "asks" else 1 - Decimal(p)
            if ix and (left <= 0 or price > LIMIT):
                break
            # Always retain the true observed best, even beyond the allowed limit.
            kept[p] = z
            left -= price * Decimal(z)
        result.append(kept)
    return result


def sweep(side, items):
    left = CASH
    taken = []
    for p, z in items:
        px = Decimal(p) if side == 1 else 1 - Decimal(p)
        if px > LIMIT or left <= 0:
            break
        cost = px * Decimal(z)
        taken.append(
            (px, min(cost, left), Decimal(z) if cost <= left or not px else left / px)
        )
        left -= min(cost, left)
    return taken


class Projection:
    def __init__(self, markets):
        self.u = Universe(markets)
        self.full = {}
        self.projected = {}
        self.count = Counter()

    def header(self, header):
        result = dict(
            header,
            annual_mode="observed best levels and both buy sweeps up to USD 50 at limit 0.95",
            checkpoints=[],
        )
        for item in header["checkpoints"]:
            i, ts, wall, top, bids, asks = item
            if self.u.studies[i] == "RND2-04":
                result["checkpoints"].append(item)
                continue
            d = self.full[i] = Depth([dict(bids), dict(asks)], ts, wall, top)
            self.projected[i] = cap(d.levels())
            if self.projected[i] is not None:
                result["checkpoints"].append(
                    [
                        i,
                        ts,
                        wall,
                        top,
                        *[[[p, z] for p, z in s.items()] for s in self.projected[i]],
                    ]
                )
            self.check(i, d.levels())
        return result

    def check(self, i, levels):
        retained = self.projected.get(i)
        if levels is None or retained is None:
            if levels is not None or retained is not None:
                raise ValueError("invalid coverage differs")
            self.count["unknown_book_states"] += 1
            return
        for side, name in enumerate(("bids", "asks")):
            items = sorted(
                retained[side].items(), key=lambda x: Decimal(x[0]), reverse=side == 0
            )
            if items[:1] != [tuple(r) for r in levels[name][:1]] or sweep(
                side, items
            ) != sweep(side, levels[name]):
                raise ValueError("best size or 50-dollar sweep differs")
            self.count["verified_sides"] += 1

    def event(self, event, wall):
        k, i, t = event[:3]
        if self.u.studies[i] == "RND2-04" or k not in ("d", "s"):
            if self.u.studies[i] == "RND2-04":
                self.count["unchanged_precip_events"] += 1
            if k == "t":
                self.count["unchanged_trade_messages"] += 1
            return event
        self.count["annual_input_depth_events"] += 1
        d = self.full.setdefault(i, Depth())
        d.apply(event, wall)
        levels = d.levels()
        wanted = cap(levels)
        prev = self.projected.get(i)
        out = None
        if wanted is None:
            if prev is not None:
                out = ["u", i, t]
            self.projected[i] = None
        elif k == "s" or prev is None:
            out = ["l", i, t, *[[[p, z] for p, z in s.items()] for s in wanted]]
            self.projected[i] = [dict(s) for s in out[3:]]
        else:
            changes = []
            for side in (0, 1):
                old = prev[side]
                new = wanted[side]
                changes.extend([[side, p, "0"] for p in old if p not in new])
                changes.extend(
                    [[side, p, z] for p, z in new.items() if old.get(p) != z]
                )
            if changes:
                out = ["c", i, t, changes]
                for side, p, z in out[3]:
                    if z == "0":
                        prev[side].pop(p, None)
                    else:
                        prev[side][p] = z
        self.check(i, levels)
        if out:
            self.count["annual_output_depth_events"] += 1
        return out

    def rows(self, rows):
        out = []
        for typ, wall, mono, payload in rows:
            if typ == "header":
                payload = self.header(payload)
            if typ == "frame":
                result = []
                for event in payload:
                    e = self.event(event, wall)
                    if e is not None:
                        result.append(e)
                payload = result
            out.append([typ, wall, mono, payload])
        return out
