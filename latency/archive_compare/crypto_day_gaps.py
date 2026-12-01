"""Measure disjoint category-wide trade-message gaps across three sealed UTC days."""

from functools import reduce
from hashlib import sha256
import json
from operator import or_

from .aug31_trade_gap import clock, read_sources
from .stale_report import empty_spans
from .stale_scan import DAYS, REVISION


def counts_at(hours, m):
    h, i = divmod(m, 60)
    bit = 1 << i
    return dict(
        minute_utc=clock(m),
        quote_markets=sum(bool(r[2] & bit) for r in hours[h].values()),
        trade_markets=sum(bool(r[3] & bit) for r in hours[h].values()),
    )


def gap_summary(hours, lo, hi):
    quoted = set()
    minute_counts = []
    for h in range(lo // 60, (hi - 1) // 60 + 1):
        first, last = max(0, lo - h * 60), min(60, hi - h * 60)
        mask = (1 << last) - (1 << first)
        active = {cid: r[2] for cid, r in hours[h].items() if r[2] & mask}
        quoted.update(active)
        minute_counts.extend(
            sum(bool(v & (1 << i)) for v in active.values()) for i in range(first, last)
        )
    return dict(
        utc_half_open=[clock(lo), clock(hi)],
        minutes=hi - lo,
        quote_minutes=sum(bool(x) for x in minute_counts),
        min_quote_markets=min(minute_counts),
        max_quote_markets=max(minute_counts),
        distinct_quote_markets=len(quoted),
        prior=counts_at(hours, lo - 1) if lo > 0 else None,
        first=counts_at(hours, lo),
        last=counts_at(hours, hi - 1),
        after=counts_at(hours, hi) if hi < 1440 else None,
    )


def btc_boundary(manifest, mask):
    target = next(
        t for t in manifest["targets"] if t["slug"] == "btc-updown-5m-1788217800"
    )
    if not target["acceptance_known"]:
        raise ValueError("unknown acceptance of BTC market at 23:12 UTC")
    cid = target["market"]["cid"]
    rows = mask["btc"][cid.removeprefix("0x")]
    if len(rows) != 5:
        raise ValueError("expected five minute counts")
    return dict(
        slug=target["slug"],
        cid=cid,
        minute_utc=[clock(23 * 60 + 10 + i) for i in range(5)],
        quote_messages=[r[1] for r in rows],
        last_trade_price_messages=[r[2] for r in rows],
    )


def day_summary(day):
    hours, proofs = {}, []
    rows = trades = quotes = 0
    btc = None
    for h in range(24):
        man, _, m, p = read_sources(f"{day}T{h:02d}")
        markets = m["markets"]
        hours[h] = markets
        proofs.append(p)
        rows += p["rows"]
        trades |= reduce(or_, (r[3] for r in markets.values()), 0) << (60 * h)
        quotes |= reduce(or_, (r[2] for r in markets.values()), 0) << (60 * h)
        if day == "2026-08-31" and h == 23:
            btc = btc_boundary(man, m)
    gaps = [gap_summary(hours, a, b) for a, b in empty_spans(trades, 0, 1440)]
    if sum(g["minutes"] for g in gaps) + trades.bit_count() != 1440:
        raise ValueError("gap intervals do not partition the day")
    digest = sha256(
        json.dumps(proofs, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    result = dict(
        hours=len(proofs),
        rows=rows,
        minutes_with_quotes=quotes.bit_count(),
        minutes_with_trade_messages=trades.bit_count(),
        gaps=gaps,
        chronological_hour_receipts_sha256=digest,
    )
    if btc:
        result.update(btc_boundary=btc, day_end_receipt=proofs[-1])
    return result


def report():
    days = {d: day_summary(d) for d in DAYS}
    return dict(
        archive_revision=REVISION,
        clock="timestamp + recv_lag_ms, UTC",
        category="crypto",
        day_end="24:00 denotes the exclusive start of the next date; a null after is an unobserved recovery.",
        days=days,
        totals=dict(
            hours=sum(d["hours"] for d in days.values()),
            rows=sum(d["rows"] for d in days.values()),
            quote_minutes=sum(d["minutes_with_quotes"] for d in days.values()),
            trade_minutes=sum(d["minutes_with_trade_messages"] for d in days.values()),
            gap_minutes=sum(g["minutes"] for d in days.values() for g in d["gaps"]),
            gap_intervals=sum(len(d["gaps"]) for d in days.values()),
        ),
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2))
