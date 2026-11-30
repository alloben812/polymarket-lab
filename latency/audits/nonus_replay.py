"""Read already extracted tape windows and reproduce the researcher's decision cells.

Default is offline. Optional acquisition shares the project Data API limiter.
Times are integer UTC block timestamps. All P&L is modeled in US dollars.
"""

import argparse
import hashlib
import json
import random
import time
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from functools import cache
from pathlib import Path
from statistics import median
from urllib import error, parse, request, robotparser

DATA = Path(__file__).resolve().parents[1] / "data" / "c7"
GAMMA = "https://gamma-api.polymarket.com"
TRADES = "https://data-api.polymarket.com"
UA = "release-timing-probe/1.0 (market data research)"
CASES = {
    "mex": ("bank-of-mexico-decision-in-august", "2026-08-06 19:00"),
    "rba": ("reserve-bank-of-australia-decision-in-august", "2026-08-11 04:30"),
    "uk": ("uk-gdp-growth-in-q2-2026-qoq", "2026-08-13 06:00"),
    "arg": ("argentina-monthly-inflation-july-20260714204403042", "2026-08-13 19:00"),
    "japan": ("japan-gdp-growth-in-q2-2026-qoq-annualized", "2026-08-16 23:50"),
    "ca_jun": ("canada-gdp-june-2026-mom", "2026-08-28 12:30"),
    "israel": ("bank-of-israel-decision-in-august", "2026-09-01 13:00"),
    "july": ("july-inflation-china-annual", "2026-08-09 01:30"),
    "august": ("august-inflation-china-annual", "2026-09-09 01:30"),
    "september": ("september-inflation-china-annual", "2026-10-14 01:30"),
    "october": ("october-inflation-china-annual", "2026-11-09 01:30"),
    "canada": ("canada-gdp-september-2026-mom", "2026-11-30 13:30"),
}
FROZEN_S1 = {
    "AR-CPI-aug": (
        "argentina-monthly-inflation-august-20260814110157100",
        "2026-09-10 19:00",
    ),
    "AR-CPI-oct": ("argentina-monthly-inflation-october-2026", "2026-11-12 19:00"),
    "AR-CPI-sep": ("argentina-monthly-inflation-september-2026", "2026-10-13 19:00"),
    "BANXICO-nov": ("bank-of-mexico-decision-in-november", "2026-11-05 19:00"),
    "BANXICO-sep": (
        "bank-of-mexico-decision-in-september-20260623015231258",
        "2026-09-24 19:00",
    ),
    "BCCH-oct": ("central-bank-of-chile-decision-in-october-2026", "2026-10-27 21:00"),
    "BOC-oct": (
        "bank-of-canada-decision-in-october-20260715203359314",
        "2026-10-28 13:45",
    ),
    "BOC-sep": (
        "bank-of-canada-decision-in-september-20260701223913897",
        "2026-09-02 13:45",
    ),
    "BOE-nov": (
        "bank-of-england-decision-in-november-20260730150602252",
        "2026-11-05 12:00",
    ),
    "BOE-sep": (
        "bank-of-england-decision-in-september-20260623013317237",
        "2026-09-17 11:00",
    ),
    "boi_nov": ("bank-of-israel-decision-in-november-2026", "2026-11-23 14:00"),
    "boi_oct": ("bank-of-israel-decision-in-october", "2026-10-21 13:00"),
    "BOI-sep": (
        "bank-of-israel-decision-in-september-20260710022159182",
        "2026-09-01 13:00",
    ),
    "BR-GDP-q2": ("brazil-gdp-growth-in-q2-2026-qoq", "2026-09-01 12:00"),
    "CA-GDP-aug": ("canada-gdp-august-2026-mom", "2026-10-30 12:30"),
    "CA-GDP-jul": ("canada-gdp-july-2026-mom", "2026-09-29 12:30"),
    "CBR-oct": (
        "bank-of-russia-decision-in-october-20260724021538830",
        "2026-10-23 10:30",
    ),
    "CBR-sep": (
        "bank-of-russia-decision-in-september-20260623013858993",
        "2026-09-11 10:30",
    ),
    "DE-GDP-q3": ("germany-gdp-growth-in-q3-2026", "2026-10-30 09:00"),
    "ECB-oct": (
        "ecb-interest-rates-october-2026-20260723225848778",
        "2026-10-29 13:15",
    ),
    "ECB-sep": (
        "ecb-interest-rates-september-2026-20260616222636097",
        "2026-09-10 12:15",
    ),
    "EZ-GDP-q3": ("eurozone-gdp-growth-in-q3-2026", "2026-10-30 10:00"),
    "JP-GDP-q3": ("japan-gdp-growth-in-q3-2026-qoq-annualized", "2026-11-15 23:50"),
    "KR-GDP-q3": (
        "south-korea-gdp-growth-yoy-in-q3-2026-20260723231127764",
        "2026-10-26 23:00",
    ),
    "MX-GDP-q3": ("mexico-gdp-growth-in-q3-2026", "2026-10-30 12:00"),
    "RBA-nov": ("reserve-bank-of-australia-decision-in-november", "2026-11-03 03:30"),
    "RBA-sep": (
        "reserve-bank-of-australia-decision-in-september-20260729163823944",
        "2026-09-29 04:30",
    ),
    "rbnz": (
        "reserve-bank-of-new-zealand-decision-in-october-20260729164521631",
        "2026-10-28 01:00",
    ),
    "rbnz_sep": (
        "reserve-bank-of-new-zealand-decision-in-september-20260710022000963",
        "2026-09-02 02:00",
    ),
    "SNB-sep": ("swiss-national-bank-decision-in-september", "2026-09-24 07:30"),
    "UK-CPI-oct": ("october-inflation-uk-annual-2026", "2026-11-18 07:00"),
    "UK-CPI-sep": ("inflation-uk-annual-20260916t070000000z", "2026-10-21 06:00"),
    "UK-GDP-q3": ("uk-gdp-growth-in-q3-2026-qoq-20260813112748100", "2026-11-12 07:00"),
}
NO_CLOCK = {
    "BCB-aug": "bank-of-brazil-decision-in-august",
    "BCB-sep": "bank-of-brazil-decision-in-september-20260616232552895",
    "BCB-nov": "bank-of-brazil-decision-in-november-1785878499354",
    "RBI-aug": "reserve-bank-of-india-decision-in-august-20260630194149522",
    "RBI-oct": "reserve-bank-of-india-decision-in-october-20260908161500001",
    "BOK-aug": "bank-of-korea-decision-in-august",
    "BOK-oct": "bank-of-korea-decision-in-october",
    "BOK-nov": "bank-of-korea-decision-in-november",
    "BOJ-sep": "bank-of-japan-decision-in-september-20260616002734979",
    "BOJ-oct": "bank-of-japan-decision-in-october-20260731151537",
    "SARB-sep": "south-african-reserve-bank-decision-in-september-20260723230203732",
    "SARB-nov": "south-african-reserve-bank-decision-in-november-2026",
    "COL-sep": "central-bank-of-colombia-decision-in-september-20260630004643935",
    "COL-oct": "central-bank-of-colombia-decision-in-october",
    "july": "july-inflation-china-annual",
    "august": "august-inflation-china-annual",
    "september": "september-inflation-china-annual",
    "october": "october-inflation-china-annual",
}
FROZEN_S2 = ("mex", "rba", "uk_original", "arg", "japan", "ca_jun", "israel_original")
CASES.update(FROZEN_S1)
CASES.update({n: (slug, None) for n, slug in NO_CLOCK.items() if n not in CASES})
CASES["uk_original"] = (CASES["uk"][0], "2026-08-12 06:00")
CASES["israel_original"] = (CASES["israel"][0], "2026-08-31 13:00")
PRICE_LIMIT = Decimal(".95")


def epoch(name):
    return int(
        datetime.fromisoformat(CASES[name][1]).replace(tzinfo=timezone.utc).timestamp()
    )


@cache
def data_limiter():
    from latency.tape_sweep import fetch

    return fetch, fetch.connection()


def get(url):
    is_trades = parse.urlsplit(url).netloc == parse.urlsplit(TRADES).netloc
    if is_trades:
        limiter, db = data_limiter()
        limiter.reserve(db, "c7")
    try:
        with request.urlopen(
            request.Request(url, headers={"User-Agent": UA}), timeout=12
        ) as response:
            return response.read()
    except error.HTTPError as exc:
        if is_trades and exc.code in (403, 429):
            limiter.refusal(db, exc.code, exc.headers)
        raise


@cache
def robots_rules(host):
    try:
        raw = get(host + "/robots.txt")
    except error.HTTPError as exc:
        if exc.code in (404, 410):
            return None
        raise
    robots = robotparser.RobotFileParser()
    robots.parse(raw.decode().splitlines())
    return robots


def rules(host, path):
    robots = robots_rules(host)
    if robots is None:
        return 2.05
    if not robots.can_fetch(UA, host + path):
        raise ValueError("path disallowed by robots.txt")
    return max(2.05, robots.crawl_delay(UA) or 0, robots.crawl_delay("*") or 0)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def download(name, mode):
    slug, _ = CASES[name]
    DATA.mkdir(parents=True, exist_ok=True)
    gamma_delay = rules(GAMMA, "/events/slug/" + slug)
    trade_delay = rules(TRADES, "/v2/trades")
    time.sleep(max(gamma_delay, trade_delay))
    event = json.loads(get(GAMMA + "/events/slug/" + slug))
    if event["slug"] != slug:
        raise ValueError("unexpected event")
    fields = (
        "slug",
        "groupItemTitle",
        "conditionId",
        "clobTokenIds",
        "outcomes",
        "outcomePrices",
        "closed",
        "umaResolutionStatus",
        "volumeNum",
        "closedTime",
        "feeSchedule",
    )
    markets = [
        {k: m.get(k) for k in fields}
        for m in event["markets"]
        if json.loads(m["outcomes"]) == ["Yes", "No"]
        and (name == "canada" or float(m.get("volumeNum") or 0) >= 5000)
    ]
    if name in FROZEN_S1:
        markets = [m for m in markets if close_epoch(m) > epoch(name)]
    if mode == "anchor":
        lo, hi = anchor_bounds(markets)
        lo -= 1800
        hi += 600
    else:
        t = epoch(name)
        lo, hi = t - 60, t + 123
    sample = []
    for market in markets:
        ids = dict(
            zip(
                json.loads(market["outcomes"]),
                json.loads(market["clobTokenIds"]),
                strict=True,
            )
        )
        cid = market["conditionId"]
        params = {"condition": cid, "limit": 1000}
        newest = None
        cursors = set()
        while True:
            page = json.loads(get(TRADES + "/v2/trades?" + parse.urlencode(params)))
            trades = page["data"]
            for row in trades:
                timestamp = row["timestamp"]
                if (
                    row["condition_id"] != cid
                    or row["token_id"] != ids[row["outcome"]]
                    or row["slug"] != market["slug"]
                ):
                    raise ValueError("market or token mismatch")
                if newest is not None and timestamp > newest:
                    raise ValueError("nonmonotone page")
                newest = timestamp
                if lo <= timestamp <= hi:
                    key = {
                        k: row.get(k)
                        for k in (
                            "condition_id",
                            "token_id",
                            "transaction_hash",
                            "side",
                            "size",
                            "price",
                            "proxy_wallet",
                        )
                    }
                    item = {
                        k: row[k]
                        for k in (
                            "slug",
                            "outcome",
                            "side",
                            "size",
                            "price",
                            "timestamp",
                        )
                    }
                    item["trade_key"] = digest(key)[:24]
                    item["taker"] = hashlib.sha256(
                        row["proxy_wallet"].encode()
                    ).hexdigest()[:16]
                    sample.append(item)
            cursor = page["pagination"].get("next_cursor")
            time.sleep(trade_delay)
            if not cursor or (newest is not None and newest < lo):
                break
            if not trades or cursor in cursors:
                raise ValueError("invalid cursor progression")
            cursors.add(cursor)
            params = {"condition": cid, "cursor": cursor}
    # Persist bounded, sanitized extracts. The full API response stays in memory.
    for suffix, value in (("meta", markets), (mode, sample)):
        target = DATA / f"{name}-{suffix}.json"
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, sort_keys=True))
        tmp.replace(target)


def close_epoch(market):
    return int(datetime.fromisoformat(market["closedTime"]).timestamp())


def anchor_bounds(markets):
    times = [close_epoch(m) for m in markets]
    return min(times) - 12 * 3600, max(times)


def decimal(value):
    return Decimal(str(value))


def winners(name, markets):
    result = {}
    for m in markets:
        # Gamma recorded a proposal at capture; score Canada conditional on -0.28%.
        if name == "canada":
            result[m["slug"]] = "Yes" if m["groupItemTitle"] == "<-0.2%" else "No"
            continue
        ps = dict(
            zip(
                json.loads(m["outcomes"]),
                map(decimal, json.loads(m["outcomePrices"])),
                strict=True,
            )
        )
        if (
            not m["closed"]
            or set(ps) != {"Yes", "No"}
            or set(ps.values()) != {0, 1}
            or m.get("umaResolutionStatus") != "resolved"
        ):
            raise ValueError(f"resolution missing: {m['slug']}")
        result[m["slug"]] = max(ps, key=ps.get)
    return result


def normalize(tape, resolved):
    by_market = defaultdict(list)
    for trade in tape:
        won = trade["outcome"] == resolved[trade["slug"]]
        if trade["side"] not in {"BUY", "SELL"} or trade["outcome"] not in {
            "Yes",
            "No",
        }:
            raise ValueError("unrecognised direction")
        p = decimal(trade["price"])
        p = p if won else 1 - p
        z = decimal(trade["size"])
        if not (0 < p < 1 and z > 0):
            raise ValueError("invalid trade")
        by_market[trade["slug"]].append(
            (trade["timestamp"], p, z, trade["taker"], won == (trade["side"] == "BUY"))
        )
    return by_market


def find_anchor(records, lo, hi, *, strict):
    earliest = None
    for rows in records.values():
        rows = sorted(rows, key=lambda r: r[0])
        times = [r[0] for r in rows]
        prices = [r[1] for r in rows]
        for i in range(bisect_left(times, lo), bisect_right(times, hi)):
            t = times[i]
            if earliest is not None and t >= earliest:
                break
            if prices[i] < decimal(".90"):
                continue
            left = bisect_left(times, t - 1800)
            right = bisect_left(times, t)
            prior = prices[left:right]
            if not prior and not strict and right:
                prior = [prices[right - 1]]
            if not prior or median(prior) > decimal(".75"):
                continue
            forward = prices[
                bisect_left(times, t + (1 if strict else 60)) : bisect_right(
                    times, t + 600
                )
            ]
            if (not forward and strict) or any(p < decimal(".85") for p in forward):
                continue
            earliest = t
            break
    return earliest


def filled(rows, arrival, lag, mode, budget, fee, payout=1):
    eligible = [
        r
        for r in rows
        if r[1] <= PRICE_LIMIT and arrival + lag <= r[0] <= arrival + lag + 2
    ]
    if mode == "BI":
        first = min((r[0] for r in rows if r[1] < PRICE_LIMIT), default=-1)
        eligible = [r for r in eligible if r[0] > first]
    fraction = 1 if mode == "U" else len({r[3] for r in eligible}) + 1
    cash = decimal(budget)
    net = decimal(0)
    for _, p, z, _ in sorted(eligible, key=lambda r: r[1]):
        qty = min(cash / p, z / fraction)
        cash -= qty * p
        net += qty * (payout - p - fee * p * (1 - p))
    return net


GRID = [(a, b, "S") for a in (1, 3, 10) for b in (20, 50, 200)] + [
    (a, 20, s) for a in (1, 3) for s in ("U", "BI")
]


def statistics(records, t, rate, lag):
    sides = defaultdict(list)
    losers = defaultdict(list)
    right = defaultdict(Decimal)
    stale = defaultdict(Decimal)
    first_cost = defaultdict(Decimal)
    first_count = Counter()
    if t is not None:
        for slug, rows in records.items():
            for timestamp, p, z, taker, correct in rows:
                b = timestamp - t
                if b < 0 or b > 123:
                    continue
                if not correct:
                    losers[slug].append((b, 1 - p, z, taker))
                    continue
                sides[slug].append((b, p, z, taker))
                net = z * (1 - p) * (1 - rate * p)
                right[b] += net
                if p < PRICE_LIMIT:
                    stale[b] += net
                    first_cost[b] += z * p
                    first_count[b] += 1
    first = min(stale, default=None)
    cells = {}
    market_nets = {}
    coin_nets = {}
    for a, b, s in GRID:
        key = f"{a}/{b}/{s}"
        per_market = {
            slug: filled(rows, a, lag, s, b, rate) for slug, rows in sides.items()
        }
        cells[key] = sum(per_market.values())
        if b == 20 and a in (1, 3) and s == "S":
            market_nets[key] = sorted(
                [x for x in per_market.values() if x > 0], reverse=True
            )
            wrong = sum(filled(rows, a, lag, s, b, rate, 0) for rows in losers.values())
            coin_nets[key] = (cells[key] + wrong) / decimal(2)
    return {
        "anchor": t,
        "first_stale_block": first,
        "first_n": first_count[first],
        "first_cost": first_cost[first],
        "first_stale_net": stale[first] if first is not None else 0,
        "strict_123s": sum(stale.values()),
        "right_123s": sum(right.values()),
        "right_first_stale_block": right[first] if first is not None else 0,
        "cells": cells,
        "market_nets": market_nets,
        "coin_nets": coin_nets,
    }


def read_case(name, mode, rate, dedup=False, strict=False, lag=3):
    markets = json.loads((DATA / f"{name}-meta.json").read_text())
    tape = json.loads((DATA / f"{name}-{mode}.json").read_text())
    keys = {row["trade_key"]: row for row in tape}
    repeated = len(tape) - len(keys)
    if dedup:
        tape = list(keys.values())
    by_market = normalize(tape, winners(name, markets))
    if mode == "anchor":
        anchor = find_anchor(by_market, *anchor_bounds(markets), strict=strict)
        by_lag = {
            f"D+{lag}": statistics(by_market, anchor, rate, lag) for lag in (0, 3)
        }
    else:
        by_lag = {f"T+{lag}": statistics(by_market, epoch(name), rate, lag)}
    return {
        "markets": len(markets),
        "rows": len(tape),
        "repeated_keys": repeated,
        **by_lag,
    }


def summarize(cases, lag, days=122):
    clusters = defaultdict(lambda: defaultdict(Decimal))
    for result in cases.values():
        record = result[lag]
        if record["anchor"] is not None:
            for cell, v in record["cells"].items():
                clusters[record["anchor"]][cell] += v
    out = {
        "releases": len(cases),
        "markets": sum(r["markets"] for r in cases.values()),
        "clusters": len(clusters),
        "repeated_keys": sum(r["repeated_keys"] for r in cases.values()),
        "strict_123s": sum(r[lag]["strict_123s"] for r in cases.values()),
        "months": {},
        "rows": sum(r["rows"] for r in cases.values()),
    }
    for cell in (f"{a}/{b}/{s}" for a, b, s in GRID):
        vals = [clusters[t][cell] for t in sorted(clusters)]
        out["months"][cell] = sum(vals) * decimal("30.4") / days
        if cell in {"1/20/S", "3/20/S"}:
            ordered = sorted(
                [v for r in cases.values() for v in r[lag]["market_nets"][cell]],
                reverse=True,
            )
            blind = sum(r[lag]["coin_nets"][cell] for r in cases.values())
            out.setdefault("stress", {})[cell] = {
                "filled_markets": len(ordered),
                "filled_clusters": sum(v > 0 for v in vals),
                "drop_best_release_month": (sum(vals) - max(vals, default=0))
                * decimal("30.4")
                / days,
                "drop_top10_markets_month": sum(ordered[10:]) * decimal("30.4") / days,
                "coin_month": blind * decimal("30.4") / days,
            }
        if cell not in {"1/20/S", "3/20/S", "3/20/BI"} or not vals:
            continue
        n = len(vals)
        rng = random.Random(1)
        estimates = sorted(
            sum(vals[rng.randrange(n)] for _ in range(n)) for _ in range(10000)
        )
        out.setdefault("bootstrap95", {})[cell] = [
            estimates[i] * decimal("30.4") / days for i in (250, 9750)
        ]
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("events", nargs="*")
    cli.add_argument(
        "--set", choices=("F", "corrected", "N", "china", "canada"), default="F"
    )
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--dedup",
        action="store_true",
        help="drop identical public fill fingerprints, a sensitivity only",
    )
    cli.add_argument(
        "--strict-anchor",
        action="store_true",
        help="require pre-window prints and at least one followup in the next ten minutes; reject any observed retrace there",
    )
    cli.add_argument("--details", action="store_true")
    cli.add_argument(
        "--lag",
        type=int,
        choices=(1, 2, 3, 4),
        default=3,
        help="integer block-to-match lag; fixed-time releases only",
    )
    cli.add_argument("--period", choices=("whole", "early", "late"), default="whole")
    cli.add_argument("--rate", type=Decimal, default=Decimal(".01"))
    args = cli.parse_args()
    mode = "anchor" if args.set == "N" else "tape"
    events = {
        "F": [*FROZEN_S1, *FROZEN_S2],
        "N": list(NO_CLOCK),
        "china": ["july", "august", "september", "october"],
        "canada": ["canada"],
    }
    events["corrected"] = [
        {"uk_original": "uk", "israel_original": "israel"}.get(n, n)
        for n in events["F"]
    ]
    selection = args.events or events[args.set]
    cases = {}
    cutoff = int(datetime(2026, 10, 15, tzinfo=timezone.utc).timestamp())
    if mode == "anchor" and (args.period != "whole" or args.lag != 3):
        cli.error("--period and --lag apply to fixed release times")
    for name in selection:
        if (
            name not in CASES
            or (mode == "anchor" and name not in NO_CLOCK)
            or (mode == "tape" and not CASES[name][1])
        ):
            cli.error(f"no {mode} case named {name}")
        if args.period != "whole" and (epoch(name) < cutoff) != (
            args.period == "early"
        ):
            continue
        if args.fetch:
            download(name, mode)
        cases[name] = read_case(
            name, mode, args.rate, args.dedup, args.strict_anchor, args.lag
        )
    output = {
        lag: summarize(cases, lag, {"whole": 122, "early": 75, "late": 47}[args.period])
        for lag in (("D+0", "D+3") if mode == "anchor" else (f"T+{args.lag}",))
    }
    if args.details:
        output["releases"] = cases
    print(
        json.dumps(
            output, indent=2, ensure_ascii=False, default=lambda n: float(round(n, 5))
        )
    )


if __name__ == "__main__":
    main()
