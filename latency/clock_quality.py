"""Independent UTC checks shared by the paper reports on this Mac."""

from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import math
from pathlib import Path
import re
import subprocess
import time

from latency.run import DATA, write_json

SERVERS = ("time.apple.com", "time.cloudflare.com")
INTERVAL_MS = 600_000
MAX_INTERVAL_MS = INTERVAL_MS + 120_000
THRESHOLD_MS = 20
DIRECTORY = DATA / "mac-clock"


def observe(server):
    try:
        result = subprocess.run(
            ["/usr/bin/sntp", "-t", "3", server],
            capture_output=True,
            text=True,
            timeout=8,
        )
        fields = re.search(
            r"([+-][0-9]+\.[0-9]+)\s+\+/-\s*([0-9.]+)", result.stdout + result.stderr
        )
        if result.returncode == 0 and fields:
            return dict(
                offset_ms=float(fields[1]) * 1000,
                uncertainty_ms=float(fields[2]) * 1000,
            )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


def sample_if_due(directory=DIRECTORY):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    slot = time.time_ns() // 1_000_000 // INTERVAL_MS
    dest = directory / f"{slot}.json"
    if dest.exists():
        return
    with (directory / "sample.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if dest.exists():
            return
        wall, mono = time.time_ns() // 1_000_000, time.monotonic_ns() // 1_000_000
        with ThreadPoolExecutor(max_workers=len(SERVERS)) as pool:
            replies = dict(zip(SERVERS, pool.map(observe, SERVERS)))
        end = time.time_ns() // 1_000_000
        end_mono = time.monotonic_ns() // 1_000_000
        write_json(
            dest,
            dict(
                start_ms=wall,
                end_ms=end,
                mono_ms=end_mono,
                step_ms=(end - wall) - (end_mono - mono),
                servers=replies,
            ),
        )


def bound(row):
    bounds = []
    for server in SERVERS:
        reply = row["servers"].get(server)
        if not reply:
            return None
        offset, error = reply["offset_ms"], reply["uncertainty_ms"]
        if not math.isfinite(offset) or not math.isfinite(error) or error < 0:
            return None
        bounds.append(abs(offset) + error)
    return max(bounds)


class ClockSeries:
    def __init__(self, samples):
        self.rows = sorted(samples, key=lambda r: r["end_ms"])
        self.ends = [r["end_ms"] for r in self.rows]

    @classmethod
    def read(cls, start, end, directory=DIRECTORY):
        rows = []
        for slot in range(
            (start - MAX_INTERVAL_MS) // INTERVAL_MS,
            (end + MAX_INTERVAL_MS) // INTERVAL_MS + 1,
        ):
            path = directory / f"{slot}.json"
            if path.exists():
                rows.append(json.loads(path.read_text()))
        return cls(rows)

    def classify(self, first, last):
        """Label a decision interval using the Mac UTC observations that bracket it."""
        if first is None or last is None or last < first:
            return "unknown"
        lo = bisect_right(self.ends, first) - 1
        if lo < 0:
            return "unknown"
        hi = bisect_right(self.ends, last)
        if hi == len(self.rows):
            if last != self.ends[-1]:
                return "unknown"
            hi -= 1
        elif hi > 0 and self.ends[hi - 1] == last:
            hi -= 1
        span = self.rows[lo : hi + 1]
        for left, right in zip(span, span[1:]):
            wall = right["end_ms"] - left["end_ms"]
            mono = right["mono_ms"] - left["mono_ms"]
            if not 0 < wall <= MAX_INTERVAL_MS or abs(wall - mono) > THRESHOLD_MS:
                return "unknown"
        if any(abs(r["step_ms"]) > THRESHOLD_MS for r in span):
            return "unknown"
        bounds = [bound(r) for r in span]
        if any(v is not None and v > THRESHOLD_MS for v in bounds):
            return "over"
        if any(v is None for v in bounds):
            return "unknown"
        return "within"

    def summary(self, start, end):
        values = [
            bound(r) if abs(r["step_ms"]) <= THRESHOLD_MS else None
            for r in self.rows
            if start <= r["end_ms"] < end
        ]
        valid = [v for v in values if v is not None]
        maximum = f"{max(valid):.2f} мс" if valid else "нет измерения"
        return (
            f"Проверки часов Mac по NTP за сутки: {len(values)}. "
            f"С границей свыше 20 мс — {sum(v > THRESHOLD_MS for v in valid)}, "
            f"без двух полных ответов или с изменением часов — {len(values) - len(valid)}. "
            f"Наибольшая сумма модуля смещения и погрешности — {maximum}."
        )
