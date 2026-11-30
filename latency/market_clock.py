"""Bound local minus exchange time using the public CLOB clock (whole Unix seconds)."""

import json
import time
from urllib.request import Request, urlopen


def measure_clock():
    samples = []
    for _ in range(4):
        start = time.time_ns() // 1_000_000
        try:
            request = Request(
                "https://clob.polymarket.com/time",
                headers={
                    "User-Agent": "release-timing-probe/1.0 (market data research)",
                    "Cache-Control": "no-cache",
                },
            )
            with urlopen(request, timeout=1) as response:
                second = json.loads(response.read(32))
                age = response.headers.get("Age", "0")
                cache = response.headers.get("CF-Cache-Status", "").upper()
            end = (time.time_ns() + 999_999) // 1_000_000
            if (
                type(second) is int
                and age == "0"
                and cache not in {"HIT", "STALE", "UPDATING"}
                and end >= start
            ):
                samples.append((start - (second + 1) * 1000, end - second * 1000))
        except (OSError, ValueError):
            pass
        time.sleep(0.12)
    if not samples:
        return {"status": "unknown"}
    lo = max(lo for lo, _ in samples)
    hi = min(hi for _, hi in samples)
    if lo > hi:
        return {"status": "inconsistent", "samples": len(samples)}
    return {
        "status": "bounded",
        "samples": len(samples),
        "local_minus_clob_ms": [lo, hi],
    }
