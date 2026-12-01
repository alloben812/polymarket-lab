"""Cross-check four sealed minutes of BTC market, reference and C-12 feeds."""

from collections import Counter
from datetime import UTC, datetime
import gzip
from hashlib import sha256
import json

import zstandard

from latency.run import DATA
from .minute_io import read_minute


START = 29935430
STOP = START + 4
LEGACY = "c9fc535483462d9707a462d4dba4936e658bf9d5d80aec1247e8d0861b3b9e27"
RUN = "20261130T194911Z-383d25"
SESSION = 1796071707888


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def pauses(stamps, units_per_second):
    return [
        [a, b] for a, b in zip(stamps, stamps[1:]) if b - a >= 10 * units_per_second
    ]


def measure(start, stop, *, include_observations=False):
    before, until = start * 60_000, stop * 60_000
    legacy_frames, market_frames, trades, seconds = [], [], [], set()
    socket_gaps, forward_markers, inputs, minutes = [], [], {}, []
    second_rows, public_prints = [], []
    for n in range(start, stop):
        old = DATA / "c4-legacy/runs" / LEGACY / RUN / f"{n:012}.jsonl.gz"
        new = DATA / "forward-paper/raw" / f"{n}.{SESSION}.jsonl.zst"
        slot = DATA / "rewards/slots" / f"{n}.json"
        tape = DATA / "rewards/trades" / f"{n}.json.zst"
        inputs[str(n)] = {
            k: fingerprint(v)
            for k, v in [
                ("5.2", old),
                ("5.3", new),
                ("C12_slot", slot),
                ("C12_tape", tape),
            ]
        }

        counts = Counter()
        with gzip.open(old, "rb") as stream:
            for line in stream:
                row = json.loads(line)
                if not before * 1_000_000 <= row["recv_ns"] < until * 1_000_000:
                    continue
                kind = row["kind"]
                if kind == "ws" and row.get("source") == "rest_checkpoint":
                    counts["rest_checkpoint_rows"] += 1
                elif kind == "ws":
                    at = row["frame_recv_ns"]
                    if before * 1_000_000 <= at < until * 1_000_000:
                        legacy_frames.append(at)
                        counts["ws_market_rows"] += 1
                elif kind in ("reference", "reference_error"):
                    counts[kind + "_" + row["source"]] += 1
                elif kind == "gap":
                    socket_gaps.append(
                        [
                            row["recv_ns"],
                            row["since_ns"],
                            row["reason"],
                            len(row["tokens"]),
                        ]
                    )
        refs = dict(counts)
        counts = Counter()
        with read_minute(new) as stream:
            for line in stream:
                row = json.loads(line)
                at = row["ts_ms"]
                if not before <= at < until:
                    continue
                kind = row["type"]
                if kind == "market":
                    market_frames.append(at)
                elif kind == "binance":
                    d = row["data"]
                    trades.append((at, d["T"], d["t"]))
                elif kind == "second":
                    seconds.add(row["s"])
                    if include_observations:
                        second_rows.append((row["s"], row["t_d"], row["carried"]))
                elif kind in (
                    "connect",
                    "gap",
                    "disconnect",
                    "rtt_error",
                    "clock_error",
                ):
                    forward_markers.append(
                        {
                            k: row[k]
                            for k in (
                                "type",
                                "ts_ms",
                                "feed",
                                "reason",
                                "start_ms",
                                "end_ms",
                                "since_ms",
                            )
                            if k in row
                        }
                    )
                counts[kind] += 1

        s = json.loads(slot.read_bytes())
        t = json.loads(zstandard.ZstdDecompressor().decompress(tape.read_bytes()))
        if not (
            s["minute"] == t["minute"] == n
            and t["complete"]
            and t["bracket_latest_s"] >= (n + 1) * 60
            and t["bracket_older_s"] < n * 60
        ):
            raise ValueError(f"Unbracketed public tape at {n}")
        if include_observations:
            public_prints.extend(t["rewarded_prints"])
        minutes.append(
            dict(
                minute=n,
                legacy=refs,
                forward={
                    k: counts[k]
                    for k in ("market", "binance", "binance_late", "second")
                },
                slot={
                    k: s[k]
                    for k in (
                        "eligible",
                        "both_books",
                        "universe_closed",
                        "multi_closed",
                        "last_response_ms",
                        "errors",
                    )
                },
                tape=dict(
                    identified_prints=sum(t["counts"].values()),
                    identified_cids=len(t["counts"]),
                    unassigned_rows=t["unresolved_other_rows"],
                    rewarded_prints_with_seconds=len(t["rewarded_prints"]),
                    sealed_at_ms=t["sealed_at_ms"],
                ),
            )
        )
    times = [r[0] for r in trades]
    market_pauses = pauses(market_frames, 1000)
    trades_inside = [
        dict(
            market_gap_ms=gap,
            binance_trades=[r for r in trades if gap[0] < r[0] < gap[1]],
        )
        for gap in market_pauses
    ]
    # Only seconds strictly between the observed extrema can be classified from these four files.
    missing = sorted(set(range(min(seconds), max(seconds) + 1)) - seconds)
    jumps = [
        dict(before=r, after=s, intermediate_ids=s[2] - r[2] - 1)
        for r, s in zip(trades, trades[1:])
        if s[2] != r[2] + 1
    ]
    result = dict(
        start_utc=datetime.fromtimestamp(start * 60, UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        end_exclusive_utc=datetime.fromtimestamp(stop * 60, UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        minutes=minutes,
        legacy_market_interreceipt_at_least_10s_ns=pauses(legacy_frames, 1_000_000_000),
        legacy_socket_markers_ns=socket_gaps,
        forward_market_interreceipt_at_least_10s_ms=market_pauses,
        forward_binance_interreceipt_at_least_10s_ms=pauses(times, 1000),
        forward_binance_inside_market_pauses=trades_inside,
        forward_binance_trade_id_jumps=jumps,
        forward_missing_second_keys=missing,
        forward_markers=forward_markers,
        input_sha256=inputs,
    )
    if include_observations:
        result["observations"] = dict(
            legacy=legacy_frames,
            market=market_frames,
            trades=trades,
            seconds=second_rows,
            public_prints=public_prints,
        )
    return result


def main():
    print(json.dumps(measure(START, STOP), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
