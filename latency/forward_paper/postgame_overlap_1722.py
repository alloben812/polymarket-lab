"""Check the independent BTC feeds during the 2 December 17:22 sports outage."""

from collections import Counter
from hashlib import sha256
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .minute_io import read_minute


SPORT_START_NS = 1796232140269853000
SPORT_END_NS = 1796232247960733000
FILES = {
    29937202: "4b49f0c5cb22ec3c98f582e028d9ed61745c0449e9db35df5e2cfd23e9b0985f",
    29937203: "e54bcd7808efa5294dbccaa9909f1e04b9da7b1cb12416bf4a1ee015e80d884a",
    29937204: "5e8ec268819127615e77a17aae83d5ee3f5fc920ea322d1359df5700c251cd54",
}


def report(start_ns=SPORT_START_NS, end_ns=SPORT_END_NS, files=FILES):
    start_ms = start_ns // 1_000_000
    end_ms = end_ns // 1_000_000
    market_ms, trades, inside_ids = [], [], []
    counts, boundary = Counter(), Counter()
    carried = {}
    with transfer_lock(DATA):
        for minute, expected in files.items():
            (path,) = (DATA / "forward-paper/raw").glob(f"{minute}.*.jsonl.zst")
            if sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Changed sealed input {path.name}")
            with read_minute(path) as stream:
                for line in stream:
                    row = json.loads(line)
                    kind, received = row["type"], row["ts_ms"]
                    if kind == "binance":
                        trades.append((row["data"]["T"], received))
                    # A receipt in either boundary millisecond cannot be ordered
                    # against the sub-millisecond sports timestamps.
                    if received in (start_ms, end_ms):
                        boundary[kind] += 1
                    if not start_ms < received < end_ms:
                        continue
                    counts[kind] += 1
                    if kind == "market":
                        market_ms.append(received)
                    elif kind == "binance":
                        inside_ids.append(row["data"]["t"])
                    elif kind == "second" and row["carried"]:
                        carried[row["s"]] = row["t_d"]
    matching = [(trade // 1000, at) for trade, at in trades if trade // 1000 in carried]
    return {
        "sports_gap_ns": [start_ns, end_ns],
        "market_messages": len(market_ms),
        "first_last_market_ms": [market_ms[0], market_ms[-1]],
        "longest_internal_market_interval_ms": max(
            b - a for a, b in zip(market_ms, market_ms[1:])
        ),
        "binance_trades": len(inside_ids),
        "first_last_trade_id": [inside_ids[0], inside_ids[-1]],
        "trade_ids_consecutive": all(b == a + 1 for a, b in zip(inside_ids, inside_ids[1:])),
        "gap_markers": counts["gap"],
        "disconnects": counts["disconnect"],
        "emitted_seconds": counts["second"],
        "carried_seconds": len(carried),
        "carried_seconds_with_exchange_trades_in_files": len({second for second, _ in matching}),
        "trades_for_carried_seconds_in_files": len(matching),
        "of_these_trades_received_after_decision": sum(at > carried[s] for s, at in matching),
        "excluded_boundary_ms_counts": dict(boundary),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
