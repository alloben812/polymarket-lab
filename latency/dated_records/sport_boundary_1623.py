"""Compare Mac receipt clocks in the two sealed recordings against the 16:23 sports gap."""

from bisect import bisect_left, bisect_right
import json

from latency.forward_paper.minute_io import read_minute
from latency.run import DATA
from .annual_coverage import digest, stamp
from .recorder import entries

LEFT = 1796142183680410000
RIGHT = 1796142193834495000
BTC = "forward-paper/raw/29935703.1796137803579.jsonl.zst"
DATED = "dated-records/recorder/segments/01796142000000288000.jsonl.zst"
SHA = {
    BTC: "37bc0ed8bbc9dc815b2db5a433daa9a7895ffee2f2ace82b9a6665f966525cda",
    DATED: "e8ddb1da4cff931c866f21822d9f65e4ac932b164764007546f16c6436b3dd14",
}


def brackets(times, unit_ns):
    ordered = sorted(times)
    left = bisect_right(ordered, LEFT)
    right = bisect_left(ordered, RIGHT)
    if not 0 < left <= right < len(ordered):
        raise ValueError("recording does not bracket both sports boundaries")
    inside = ordered[left:right]
    neighbors = ordered[left - 1 : right + 1]
    # ts_ms is truncated on the Mac. Rows sharing a boundary millisecond
    # cannot be ordered relative to the sports feed's submillisecond receipt.
    certain = sum(LEFT < t and t + unit_ns <= RIGHT for t in neighbors)
    possible = sum(t < RIGHT and t + unit_ns - 1 > LEFT for t in ordered)
    return dict(
        recorded_clock_unit_ns=unit_ns,
        rows_inside_by_recorded_stamp=len(inside),
        distinct_receipt_stamps_inside=len(set(inside)),
        possible_intrawindow_row_count=[certain, possible],
        neighboring_stamps_at_start=[stamp(t) for t in ordered[left - 1 : left + 1]],
        neighboring_stamps_at_end=[stamp(t) for t in ordered[right - 1 : right + 1]],
        max_adjacent_receipt_interval_ns_including_edges=max(
            b - a for a, b in zip(neighbors, neighbors[1:])
        ),
    )


def receipt():
    for name, sha in SHA.items():
        if digest(DATA / name) != sha:
            raise ValueError(f"changed input: {name}")
    with read_minute(DATA / BTC) as stream:
        btc = [json.loads(line) for line in stream]
    wire, updates = [], []
    for kind, wall, _, payload in entries(DATA / DATED):
        if kind in ("frame", "heartbeat"):
            wire.append(wall)
        if kind == "frame" and payload:
            updates.append(wall)
        if kind == "end":
            if payload["reason"] != "rotate" or payload["confirmed_ns"] <= RIGHT:
                raise ValueError("unexpected dated recorder footer")
    return dict(
        interval_open_utc=[stamp(LEFT), stamp(RIGHT)],
        duration_ns=RIGHT - LEFT,
        sports_boundaries="5.11 global ConnectionClosedError since_ns and connected until_ns",
        inputs_sha256=SHA,
        btc_market_feed_rows=brackets(
            [r["ts_ms"] * 10**6 for r in btc if r["type"] == "market"], 10**6
        ),
        binance_trade_rows=brackets(
            [r["ts_ms"] * 10**6 for r in btc if r["type"] == "binance"], 10**6
        ),
        btc_second_closure_rows=brackets(
            [r["ts_ms"] * 10**6 for r in btc if r["type"] == "second"], 10**6
        ),
        btc_gap_markers_in_sealed_minute=sum(r["type"] == "gap" for r in btc),
        dated_wire_frames_or_heartbeats=brackets(wire, 1),
        dated_nonempty_market_frames=brackets(updates, 1),
        interpretation=(
            "На обоих каналах продолжался приём. Один непустой кадр dated может содержать "
            "несколько обновлений; строка рыночного потока BTC не равна отдельной сделке. "
            "Цена конкретного рынка могла стать неизвестной даже при непрерывном приёме "
            "других рынков. Для 5.3 диапазон числа строк учитывает точность часов до 1 мс."
        ),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
