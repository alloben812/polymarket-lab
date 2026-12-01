"""Reproduce the two post-JOLTS BTC receipt gaps from sealed minutes on December 1."""

from hashlib import sha256
import json

from latency.run import DATA
from .minute_io import read_minute


MINUTES = {
    29935632: "0639172217bfbe79bb4541806c9982d470b718f7c505c84dca0025bb6e71d99f",
    29935693: "cf20206e50b5079ac9dfaa6617b5097310f05ff046ad5a416dc7f9873024ed78",
}


def measure(minute, digest):
    path = DATA / "forward-paper/raw" / f"{minute}.1796137803579.jsonl.zst"
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Sealed minute changed: {path.name}")
    with read_minute(path) as stream:
        rows = [json.loads(line) for line in stream]
    gap, = (r for r in rows if r["type"] == "gap" and r["feed"] == "market")
    market = [r["ts_ms"] for r in rows if r["type"] == "market"]
    left = max(t for t in market if t <= gap["start_ms"])
    right = min(t for t in market if t >= gap["end_ms"])
    ref = [r for r in rows if r["type"] == "binance"]
    inside = [r for r in ref if left < r["ts_ms"] < right]
    ids = [r["data"]["t"] for r in inside]
    seconds = [r for r in rows if r["type"] == "second" and left < r["ts_ms"] < right]
    carried = {r["s"]: r["t_d"] for r in seconds if r["carried"]}
    # Use exchange trade time to identify the candle. Compare Mac receipt with
    # its recorded decision time to test whether the model could have used it.
    for_carried = [r for r in ref if r["data"]["T"] // 1000 in carried]
    return dict(
        minute=minute, sha256=digest, last_market_ms=left, first_market_ms=right,
        interval_ms=right - left, connection_restored_ms=gap["end_ms"],
        reference_prints=len(ids), reference_ids=[ids[0], ids[-1]],
        consecutive_ids=all(y == x + 1 for x, y in zip(ids, ids[1:])),
        max_reference_receipt_minus_trade_ms=max(r["ts_ms"] - r["data"]["T"] for r in inside),
        emitted_seconds=len(seconds), carried_seconds=len(carried),
        carried_seconds_with_trades=len({r["data"]["T"] // 1000 for r in for_carried}),
        carried_seconds_trades=len(for_carried),
        trades_after_decision=sum(r["ts_ms"] > carried[r["data"]["T"] // 1000] for r in for_carried),
    )


if __name__ == "__main__":
    print(json.dumps([measure(m, digest) for m, digest in MINUTES.items()], indent=2))
