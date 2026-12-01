"""Verify the 17–19 UTC September 3 crypto receipts and look up their BTC CIDs in C8."""

from hashlib import sha256
import json

from .aug31_trade_gap import clock, read_hour
from .stale_scan import OUT, REVISION
from latency.tape_sweep.full_store import open_readonly


DAY = "2026-09-03"


def hour_summary(day, hour):
    markets, btc, receipt = read_hour(hour, day)
    quotes = [
        sum(bool(row[2] & (1 << i)) for row in markets.values()) for i in range(60)
    ]
    trades = [
        sum(bool(row[3] & (1 << i)) for row in markets.values()) for i in range(60)
    ]
    return (
        dict(
            receipt=receipt,
            distinct_markets=len(markets),
            minutes_with_quotes=sum(n > 0 for n in quotes),
            minutes_with_trade_messages=sum(n > 0 for n in trades),
            btc_minutes_with_rows=sum(any(counts) for _, counts in btc.values()),
            btc_minutes_with_trade_messages=sum(
                counts[2] > 0 for _, counts in btc.values()
            ),
            btc_quote_rows=sum(counts[1] for _, counts in btc.values()),
            btc_other_rows=sum(counts[0] for _, counts in btc.values()),
            btc_trade_messages=sum(counts[2] for _, counts in btc.values()),
        ),
        markets,
        btc,
        quotes,
        trades,
    )


def c8_coverage(cids):
    with open_readonly() as conn:
        conn.execute("BEGIN")
        registered = {r[0] for r in conn.execute("SELECT cid FROM main.markets")}
        verified = {r[0] for r in conn.execute("SELECT cid FROM full.verified")}
    if verified != registered:
        raise ValueError("Different registered and verified C8 universe")
    return dict(
        verified_markets=len(verified),
        sorted_verified_ids_sha256=sha256(
            ("\n".join(sorted(verified)) + "\n").encode()
        ).hexdigest(),
        verified_target_ids_by_hour={
            h: sorted(ids & verified) for h, ids in cids.items()
        },
    )


def report():
    hours, windows, by_minute, cids = {}, [], {}, {}
    quote_ids = set()
    hour_masks = {}
    for h in (17, 18):
        summary, markets, btc, quotes, trades = hour_summary(DAY, h)
        key = summary["receipt"]["hour"]
        hours[key] = summary
        hour_masks[h] = markets
        manifest = json.loads((OUT / "manifests" / f"{key}.json").read_bytes())
        cids[key] = set()
        for target in manifest["targets"]:
            first = target["start_ms"] // 60000 % 1440
            cid = target["market"]["cid"]
            cids[key].add(cid)
            counts = [btc[first + i][1] for i in range(5)]
            windows.append(
                dict(
                    start_utc=clock(first),
                    slug=target["slug"],
                    cid=cid,
                    acceptance_known=target["acceptance_known"],
                    rows_by_minute=[sum(v) for v in counts],
                    trade_messages=sum(v[2] for v in counts),
                )
            )
        for i, (q, n) in enumerate(zip(quotes, trades)):
            minute = h * 60 + i
            _, (_, btc_quotes, btc_trades) = btc[minute]
            by_minute[minute] = dict(
                quote_markets=q,
                trade_markets=n,
                btc_quote_rows=btc_quotes,
                btc_trade_messages=btc_trades,
            )
    last = max(i for i, counts in by_minute.items() if counts["trade_markets"])
    gap = range(last + 1, 19 * 60)
    for h in (17, 18):
        # Only the already loaded per-market quote masks are needed for the union.
        lo = max(0, gap.start - h * 60)
        valid = ((1 << 60) - 1) ^ ((1 << lo) - 1)
        quote_ids.update(cid for cid, row in hour_masks[h].items() if row[2] & valid)
    controls = {}
    for other_day in ("2026-08-26", "2026-08-31"):
        controls[other_day] = hour_summary(other_day, 18)[0]
    q_counts = [by_minute[i]["quote_markets"] for i in gap]
    return dict(
        archive_day=DAY,
        archive_revision=REVISION,
        received_time_basis="timestamp + recv_lag_ms",
        hours=hours,
        btc_windows=windows,
        gap=dict(
            last_minute_with_trades=clock(last),
            first_without=clock(gap.start),
            reviewed_end_exclusive=clock(gap.stop),
            duration_at_least_minutes=len(gap),
            quote_minutes=sum(n > 0 for n in q_counts),
            min_quote_markets=min(q_counts),
            max_quote_markets=max(q_counts),
            distinct_quote_markets=len(quote_ids),
            boundary_minutes={
                clock(i): by_minute[i]
                for i in (last, last + 1, 17 * 60 + 59, 18 * 60, 18 * 60 + 59)
            },
        ),
        controls_18_utc=controls,
        c8=c8_coverage(cids),
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2))
