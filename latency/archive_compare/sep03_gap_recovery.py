"""Locate the first crypto trade minute after the September 3 archive gap."""

from hashlib import sha256
import json
from pathlib import Path

from .aug31_trade_gap import clock, read_hour


PRIOR = Path(__file__).with_name("sep03_evening_gap.json")


def measure():
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    date = prior["archive_day"]
    quotes, trades, btc, inputs = {}, {}, {}, []
    for hour in (17, 18, 19):
        markets, targets, proof = read_hour(hour, date)
        if hour < 19 and proof != prior["hours"][proof["hour"]]["receipt"]:
            raise ValueError(f"input receipt changed: {proof['hour']}")
        inputs.append(proof)
        btc.update(targets)
        for i in range(60):
            bit = 1 << i
            minute = hour * 60 + i
            quotes[minute] = {cid for cid, row in markets.items() if row[2] & bit}
            trades[minute] = {cid for cid, row in markets.items() if row[3] & bit}
    last = max(i for i in trades if i < 19 * 60 and trades[i])
    after = min(i for i in trades if i >= 19 * 60 and trades[i])
    gap = range(last + 1, after)
    if clock(gap.start) != prior["gap"]["first_without"] or any(trades[i] for i in gap):
        raise ValueError("prior gap not contiguous with new hour")
    recovery_stop = next(
        (i for i in range(after + 1, 20 * 60) if not trades[i]), 20 * 60
    )
    boundaries = {}
    for i in sorted(
        {
            last,
            gap.start,
            19 * 60 - 1,
            19 * 60,
            after - 1,
            after,
            after + 1,
            recovery_stop - 1,
            recovery_stop,
            20 * 60 - 1,
        }
        & set(btc)
    ):
        slug, (other, book, trade) = btc[i]
        boundaries[clock(i)] = dict(
            category_quote_markets=len(quotes[i]),
            category_trade_markets=len(trades[i]),
            btc_slug=slug,
            btc_quote_rows=book,
            btc_other_rows=other,
            btc_trade_messages=trade,
        )
    return dict(
        date_utc=date,
        source="C11 crypto archive, receive minute (timestamp + recv_lag_ms)",
        prior_receipt_sha256=sha256(prior_raw).hexdigest(),
        input_hours=inputs,
        gap=dict(
            utc_half_open=[clock(gap.start), clock(after)],
            minutes=len(gap),
            minutes_with_quotes=sum(bool(quotes[i]) for i in gap),
            distinct_markets_with_quotes=len(set().union(*(quotes[i] for i in gap))),
            min_markets_with_quotes_in_a_minute=min(len(quotes[i]) for i in gap),
            max_markets_with_quotes_in_a_minute=max(len(quotes[i]) for i in gap),
            category_minutes_with_trades=sum(bool(trades[i]) for i in gap),
            btc=dict(
                windows=len({btc[i][0] for i in gap}),
                minutes_with_quotes=sum(btc[i][1][1] > 0 for i in gap),
                quote_rows=sum(btc[i][1][1] for i in gap),
                other_rows=sum(btc[i][1][0] for i in gap),
                trade_messages=sum(btc[i][1][2] for i in gap),
            ),
        ),
        recovery=dict(
            first_trade_minute=clock(after),
            consecutive_trade_minutes=recovery_stop - after,
            first_following_minute_without_trades=clock(recovery_stop)
            if recovery_stop < 20 * 60
            else None,
            markets_with_trades_and_quotes_same_minute=len(
                trades[after] & quotes[after]
            ),
            markets_with_trades_and_previous_minute_quotes=len(
                trades[after] & quotes[after - 1]
            ),
            remaining_19_utc_minutes_with_trades=sum(
                bool(trades[i]) for i in range(recovery_stop, 20 * 60)
            ),
        ),
        boundaries_utc=boundaries,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2, sort_keys=True))
