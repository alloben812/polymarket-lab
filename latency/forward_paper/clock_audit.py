"""Compare logged BTC closes with recorded trades around complete receipt minutes."""

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
from statistics import median
import time

from latency.forward_paper.minute_io import minute_files, minute_id, read_minute

RAW = Path(__file__).resolve().parents[1] / "data" / "forward-paper" / "raw"
TAIL_MS = 2000


def compare(rows, start, end):
    closes, trades = {}, {}
    counts = Counter()
    for r in rows:
        stamp, kind = r.get("ts_ms"), r["type"]
        if stamp is None:
            continue
        if start <= stamp < end:
            counts[kind] += 1
        if kind == "second" and start <= r["s"] * 1000 < end:
            closes[r["s"]] = r
        if (
            kind == "binance"
            and start <= r["data"]["T"] < end
            and stamp <= end + TAIL_MS
        ):
            d = r["data"]
            sec = d["T"] // 1000
            if sec not in trades or d["t"] > trades[sec][0]:
                trades[sec] = (d["t"], float(d["p"]), stamp)
    common = closes.keys() & trades.keys()
    diff = [s for s in common if closes[s]["close"] != trades[s][1]]
    end_lags = [closes[s]["t_d"] - (s + 1) * 1000 for s in common]
    return dict(
        start_ms=start,
        end_ms=end,
        lookahead_for_audit_ms=TAIL_MS,
        received_trades=counts["binance"],
        late=counts["binance_late"],
        logged_seconds=len(closes),
        seconds_with_trade_and_close=len(common),
        different_final_trade_close=len(diff),
        different_and_final_trade_received_by_local_grace=sum(
            trades[s][2] <= (s + 1) * 1000 + 250 for s in diff
        ),
        median_close_local_ms_after_second_end=median(end_lags) if end_lags else None,
        received_gap_records=counts["gap"],
    )


def rows_near(raw, start, end):
    if int(time.time() * 1000) < end + TAIL_MS:
        raise ValueError(
            "Wait for the end of the receipt interval and two seconds of subsequent trades"
        )
    first, last = start // 60000, end // 60000
    paths = {}
    for path in minute_files(raw):
        minute, session = minute_id(path)
        if first - 1 <= minute <= last:
            paths.setdefault(minute, {})[session] = path
    if any(len(paths.get(n, {})) != 1 for n in range(first, last)):
        raise ValueError("Choose complete minutes with exactly one recording session")
    sessions = {next(iter(paths[n])) for n in range(first, last)}
    if len(sessions) != 1 or None in sessions:
        raise ValueError("Choose minutes belonging to a single recording session")
    session = sessions.pop()
    for n in range(first - 1, last + 1):
        path = paths.get(n, {}).get(session)
        if n == first - 1 and path is None:
            continue
        if path is None:
            raise ValueError("Missing BTC receipt tail for this recording session")
        with read_minute(path) as stream:
            for line in stream:
                row = json.loads(line)
                if (
                    n == last
                    and row["type"] == "binance"
                    and row["ts_ms"] > end + TAIL_MS
                ):
                    # Binance trades are written in connection receipt order.
                    # Validate the rest of the sealed frame before accepting that watermark.
                    while stream.read(1024 * 1024):
                        pass
                    return
                yield row
    raise ValueError("No BTC receipt watermark past the end of the comparison")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("start", help="UTC minute, for example 2026-11-30T16:29:00Z")
    ap.add_argument("minutes", type=int)
    args = ap.parse_args()
    dt = datetime.fromisoformat(args.start.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.second or dt.microsecond or args.minutes <= 0:
        ap.error(
            "Expected an aligned minute with an explicit time zone and a positive duration"
        )
    start = int(dt.timestamp() * 1000)
    end = start + args.minutes * 60000
    print(json.dumps(compare(rows_near(RAW, start, end), start, end), indent=2))
