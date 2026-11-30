"""Interval calibration of a public Binance UTC candle anchor on the Mac receipt clock."""

import json
import time
from urllib.request import Request, urlopen


def sample():
    wall = time.time_ns()
    mono = time.monotonic_ns()
    req = Request(
        "https://data-api.binance.vision/api/v3/time",
        headers={
            "User-Agent": "timing-research/1.0",
            "Cache-Control": "no-cache",
            "Accept": "application/json",
        },
    )
    with urlopen(req, timeout=2) as reply:
        raw = json.loads(reply.read(128))
        if reply.headers.get("Age", "0") != "0":
            return None
    end = time.time_ns()
    elapsed = time.monotonic_ns() - mono
    if (
        not isinstance(raw, dict)
        or type(raw.get("serverTime")) is not int
        or not 0 <= end - wall <= 1_500_000_000
        or abs(end - wall - elapsed) > 10_000_000
    ):
        return None
    return {
        "from_ms": wall // 1_000_000,
        "until_ms": (end + 999_999) // 1_000_000,
        "mono_ns": mono,
        "server_ms": raw["serverTime"],
    }


def bracket(source_ms, before, after):
    if (
        not before
        or not after
        or not before["server_ms"] < source_ms <= after["server_ms"]
    ):
        return
    span = after["from_ms"] - before["from_ms"]
    if (
        not 0 < span <= 605_000
        or abs(span - (after["mono_ns"] - before["mono_ns"]) / 1e6) > 10
    ):
        return
    # Union of endpoint offset intervals plus a conservative 1 ms/s drift allowance.
    # A step between samples that reverses before the second sample cannot be detected.
    margin = 2 + (span + 999) // 1000
    intervals = [
        (x["from_ms"] - x["server_ms"] - 1, x["until_ms"] - x["server_ms"])
        for x in (before, after)
    ]
    if max(i[0] for i in intervals) > min(i[1] for i in intervals) + margin:
        return
    return [
        source_ms + min(i[0] for i in intervals) - margin,
        source_ms + max(i[1] for i in intervals) + margin,
    ]
