"""Independent scalar verification of both a BTC and a football slice on every input event."""

from collections import Counter, defaultdict
from decimal import Decimal as Money
import gzip
import json
import math

from . import fetch, full_store

FAMILIES = {"crypto-updown-5m-btc", "soccer-top-ml"}
FIELDS = [
    "eligible",
    "mark_available",
    "filled",
    "unmarked_filled",
    "capital_filled_usd",
    "valued_capital_usd",
    "shares",
    "fee_usd",
    "profit_usd",
]
ZERO, ONE = Money(0), Money(1)


def venue_prints(entries, arrival, side):
    quotes = []
    first = None
    for t, buy, outcome, price, size in entries:
        if t < arrival or t >= arrival + 30:
            continue
        if buy == 1 and side == outcome:
            price = Money(str(price))
        elif buy == 0 and side != outcome:
            price = ONE - Money(str(price))
        else:
            continue
        if price <= ZERO:
            continue
        if first is None:
            first = price
        if price <= first + Money(".02"):
            quotes.append((price, Money(str(size)) / 2))
    return quotes


def order(quotes, budget, rate):
    remaining = Money(budget)
    quantity = fee = ZERO
    for q, available in quotes:
        take = min(remaining / q, available)
        remaining -= take * q
        quantity += take
        fee += take * q * (ONE - q) * rate
        if remaining <= ZERO:
            break
    return budget - remaining, quantity, fee


def inspect():
    with gzip.open(fetch.DATA / "signal-buyers/events.jsonl.gz", "rt") as f:
        events = [e for e in map(json.loads, f) if e["fam"] in FAMILIES]
    with gzip.open(fetch.DATA / "original_sample.json.gz", "rt") as f:
        markets = {m["cid"]: m for m in json.load(f)}
    by_cid = defaultdict(list)
    for e in events:
        by_cid[e["cid"]].append(e)
    cells = defaultdict(Counter)
    with full_store.open_readonly() as db:
        full_store.require_complete(db)
        for cid, batch in by_cid.items():
            tape = list(
                reversed(
                    [r[:5] for page in full_store.market_pages(db, cid) for r in page]
                )
            )
            op = [float(q) for q in markets[cid]["op"]]
            payoff = op[0] if sorted(op) == [0, 1] else None
            for e in batch:
                for buyer, mark in (
                    ("B0", "P10"),
                    ("B0", "settlement"),
                    ("C1", "P10"),
                    ("C1", "settlement"),
                    ("C2", "settlement"),
                ):
                    if buyer == "C1" and (e["P10"] is None or not e["conf"]):
                        continue
                    if buyer == "C2" and payoff is None:
                        continue
                    side = 1 - int(payoff) if buyer == "C2" else e["side"]
                    mark0 = e["P10"] if mark == "P10" else payoff
                    for delay in (5, 15, 30, 60, 120):
                        # Bound each market search by the exact recorded time; no index
                        # or price calculations are imported from the primary estimator.
                        quotes = venue_prints(tape, e["t0"] + delay + e["ld"], side)
                        for budget in (50, 500, 5000):
                            spent, qty, fee = order(
                                quotes, budget, Money(str(e["rate"]))
                            )
                            for period in ("all", e["part"]):
                                c = cells[e["fam"], period, buyer, mark, delay, budget]
                                c["eligible"] += 1
                                c["filled"] += bool(qty)
                                c["capital_filled_usd"] += spent
                                c["shares"] += qty
                                c["fee_usd"] += fee
                                if mark0 is None:
                                    c["unmarked_filled"] += bool(qty)
                                else:
                                    c["mark_available"] += 1
                                    price0 = Money(str(mark0))
                                    val = ONE - price0 if side else price0
                                    c["valued_capital_usd"] += spent
                                    c["profit_usd"] += val * qty - spent - fee
    compared = 0
    max_difference = 0
    with gzip.open(fetch.HERE / "signal_prize_table.jsonl.gz", "rt") as f:
        for row in map(json.loads, f):
            if row["family"] not in FAMILIES:
                continue
            key = tuple(
                row[k]
                for k in ("family", "part", "buyer", "mark", "delay_s", "budget_usd")
            )
            for field in FIELDS:
                actual = float(cells[key][field])
                published = row[field]
                if not math.isclose(actual, published, rel_tol=1e-10, abs_tol=1e-7):
                    raise ValueError(
                        f"check disagrees: {key} {field} {actual} / {published}"
                    )
                max_difference = max(max_difference, abs(actual - published))
            compared += 1
    if compared != 450:
        raise ValueError(f"incomplete table: {compared}")
    return dict(
        families=sorted(FAMILIES),
        events=len(events),
        markets=len(by_cid),
        cells=compared,
        values_checked=compared * len(FIELDS),
        maximum_difference=max_difference,
    )


if __name__ == "__main__":
    print(json.dumps(inspect(), sort_keys=True))
