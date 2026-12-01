"""Verify the second September 3 evening gap across the 19 and 20 UTC receipts."""

from collections import Counter
from functools import reduce
from hashlib import sha256
import json
from operator import or_
from pathlib import Path

from .aug31_trade_gap import clock, read_hour
from .stale_report import between_observations


PRIOR = Path(__file__).with_name("sep03_gap_recovery.json")


def measure():
    raw = PRIOR.read_bytes()
    previous = json.loads(raw)
    hours, inputs, btc = {}, [], {}
    mask = 0
    for h in (19, 20):
        markets, targets, proof = read_hour(h, previous["date_utc"])
        if h == 19 and proof != previous["input_hours"][-1]:
            raise ValueError("19 UTC differs from the prior recovery receipt")
        hours[h] = markets
        inputs.append(proof)
        btc.update(targets)
        mask |= reduce(or_, (row[3] for row in markets.values())) << (h * 60)
    (span,) = [(a, b) for a, b in between_observations(mask) if a < 20 * 60 < b]
    first, recovered = span
    if clock(first) != previous["recovery"]["first_following_minute_without_trades"]:
        raise ValueError("second gap start differs from preceding receipt")
    quoted, quote_counts, boundary = set(), [], {}
    windows = {}
    for minute in range(first - 1, recovered + 2):
        h, i = divmod(minute, 60)
        bit = 1 << i
        markets = hours[h]
        quotes = {cid for cid, row in markets.items() if row[2] & bit}
        trades = {cid for cid, row in markets.items() if row[3] & bit}
        slug, (other, books, prints) = btc[minute]
        if first <= minute < recovered:
            if trades or prints:
                raise ValueError("trade observation in gap")
            quote_counts.append(len(quotes))
            quoted.update(quotes)
            w = windows.setdefault(slug, Counter())
            w.update(
                minutes=1,
                minutes_with_quotes=int(books > 0),
                quote_rows=books,
                other_rows=other,
                trade_rows=prints,
            )
        if minute in {first - 1, first, recovered - 1, recovered, recovered + 1}:
            boundary[clock(minute)] = dict(
                quote_markets=len(quotes),
                trade_markets=len(trades),
                btc_slug=slug,
                btc_quote_rows=books,
                btc_trade_messages=prints,
            )
    return dict(
        day=previous["date_utc"],
        source=previous["source"],
        hours=inputs,
        previous_receipt_sha256=sha256(raw).hexdigest(),
        utc_half_open=[clock(first), clock(recovered)],
        minutes=len(quote_counts),
        quote_minutes=sum(bool(c) for c in quote_counts),
        min_quote_markets=min(quote_counts),
        max_quote_markets=max(quote_counts),
        distinct_quote_markets=len(quoted),
        btc_windows=windows,
        btc_total={
            key: sum(w[key] for w in windows.values())
            for key in (
                "minutes",
                "minutes_with_quotes",
                "quote_rows",
                "other_rows",
                "trade_rows",
            )
        },
        boundaries=boundary,
        minutes_with_trades_from_recovery_to_2100=(mask >> recovered).bit_count(),
        minutes_from_recovery_to_2100=21 * 60 - recovered,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True, indent=2))
