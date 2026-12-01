"""Measure independent feeds during the postgame receipt gap on Dec 1, 20:49 UTC."""

from collections import Counter
import gzip
from hashlib import file_digest
import json

from latency.run import DATA
from .minute_io import read_minute


START_US, END_US = 1796158193756184, 1796158212033165
LO, END = (START_US + 999) // 1000, END_US // 1000
INPUTS = {
    "forward-paper/raw/29935969.1796137803579.jsonl.zst": "547ced6134cd52da38dba62f0b6dfd0483e317c354cf51008d2d75d8306d5f99",
    "forward-paper/raw/29935970.1796137803579.jsonl.zst": "5b04c6844adf4a5e275bf7239d9de256aa210a09e4e981750d99dd6932231fb1",
    "sources/1796158056607/book.jsonl.gz": "ba6209c69f81938efa1e5c27206d7f7983ee5a8ee8b9a7149e977d3f26bfc5ef",
}


def timing(times):
    times = sorted(times)
    left, right = max(zip(times, times[1:]), key=lambda v: v[1] - v[0])
    return dict(
        rows=len(times),
        distinct_ms=len(set(times)),
        first_ms=times[0],
        last_ms=times[-1],
        max_adjacent_ms=right - left,
        max_pair_ms=[left, right],
        leading_ms=times[0] - LO,
        trailing_ms_to_exclusive_end=END - times[-1],
    )


def report():
    frames, source_events, trades, emitted, late = [], [], [], [], []
    forward_types, source_types, controls = Counter(), Counter(), Counter()
    explicit_trade_ids = Counter()
    markers = []
    for name, expected in INPUTS.items():
        path = DATA / name
        with path.open("rb") as f:
            if file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError(f"Sealed file changed: {name}")
        source = name.startswith("sources/")
        with gzip.open(path) if source else read_minute(path) as stream:
            for line in stream:
                row = json.loads(line)
                kind, ms = (
                    (row["t"], row["ms"]) if source else (row["type"], row["ts_ms"])
                )
                inside = LO <= ms < END
                if kind in ("gap", "disconnect", "connect", "segment"):
                    start = row.get(
                        "start_ms", row.get("uncertain_since", row.get("since_ms", ms))
                    )
                    if start < END and row.get("end_ms", ms) >= LO:
                        markers.append([name, kind, ms])
                if kind == "binance":
                    trades.append((ms, row["data"]["t"], row["data"]["T"]))
                elif inside and kind == "second":
                    emitted.append(row)
                elif inside and kind == "binance_late":
                    late.append(row["trade_id"])
                elif inside and kind == "market":
                    (source_events if source else frames).append(ms)
                    for event in [row["e"]] if source else row["data"]:
                        (source_types if source else forward_types)[
                            event["event_type"]
                        ] += 1
                        if event["event_type"] == "last_trade_price" and (
                            event.get("trade_id") or event.get("transaction_hash")
                        ):
                            explicit_trade_ids["4.4" if source else "5.3"] += 1
                elif inside:
                    controls[kind] += 1
    inside_trades = [t for t in trades if LO <= t[0] < END]
    before = next(t for t in reversed(trades) if t[0] < LO)
    after = next(t for t in trades if t[0] >= END)
    ids = [t[1] for t in [before, *inside_trades, after]]
    decision = {r["s"]: r for r in emitted}
    carried = [s for s, r in decision.items() if r["carried"]]
    by_id = {t[1]: t for t in inside_trades}
    late_seconds = Counter()
    late_offsets = []
    for trade_id in late:
        ts, _, venue = by_id[trade_id]
        s = venue // 1000
        if ts <= decision[s]["t_d"]:
            raise ValueError("Late print precedes its recorded candle decision")
        late_seconds[s] += 1
        late_offsets.append(ts - decision[s]["t_d"])
    return dict(
        inputs=INPUTS,
        gap_microseconds=[START_US, END_US],
        whole_ms_half_open=[LO, END],
        market_53=dict(
            **timing(frames),
            events=forward_types,
            trade_rows_with_ids=explicit_trade_ids["5.3"],
        ),
        market_44=dict(
            **timing(source_events),
            events=source_types,
            trade_rows_with_ids=explicit_trade_ids["4.4"],
        ),
        binance=dict(
            **timing([t[0] for t in inside_trades]),
            first_id=ids[1],
            last_id=ids[-2],
            adjacent_ids_outside=[ids[0], ids[-1]],
            all_ids_consecutive=all(b == a + 1 for a, b in zip(ids, ids[1:])),
        ),
        seconds=dict(
            **timing([r["ts_ms"] for r in emitted]),
            candle_seconds=list(decision),
            carried_seconds=carried,
            raw_reference_trades_in_carried_seconds=sum(
                t[2] // 1000 in carried for t in trades
            ),
            late_prints=len(late),
            late_ids=[late[0], late[-1]],
            late_prints_by_candle=late_seconds,
            late_after_decision_ms=[min(late_offsets), max(late_offsets)],
        ),
        connection_markers_overlapping=markers,
        other_rows=controls,
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
