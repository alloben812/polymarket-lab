"""Binance serverTime for the BTC timer. Measure HTTP on an established TLS connection."""

from collections import deque
from contextlib import closing
from http.client import HTTPSConnection
import json
from pathlib import Path
from statistics import median
import time
from urllib.error import HTTPError

HOST = "data-api.binance.vision"
PATH = "/api/v3/time"
TRANSPORT = "https_request_after_tls_v1"
FOUR_HOURS = 4 * 3600 * 1000


def sample():
    with closing(HTTPSConnection(HOST, timeout=2)) as conn:
        conn.connect()
        # Fail the sample if the connected transport disappears. An implicit
        # reconnect here would put DNS and the TLS handshake inside the RTT.
        conn.auto_open = False
        start = time.time_ns()
        mono = time.monotonic_ns()
        conn.request(
            "GET",
            PATH,
            headers={
                "User-Agent": "market-observation/1.0",
                "Cache-Control": "no-cache",
                "Accept": "application/json",
            },
        )
        with conn.getresponse() as response:
            if response.status != 200:
                raise HTTPError(
                    f"https://{HOST}{PATH}",
                    response.status,
                    response.reason,
                    response.headers,
                    None,
                )
            body = response.read(129)
            end = time.time_ns()
            duration = time.monotonic_ns() - mono
            if response.getheader("Age", "0").strip() != "0" or len(body) > 128:
                return None
    reply = json.loads(body)
    if (
        not isinstance(reply, dict)
        or type(reply.get("serverTime")) is not int
        or not 0 <= end - start <= 1_500_000_000
        or abs(end - start - duration) > 10_000_000
    ):
        return None
    return {
        "from_ms": start // 1_000_000,
        "until_ms": (end + 999_999) // 1_000_000,
        "mono_ns": mono,
        "server_ms": reply["serverTime"],
        "transport": TRANSPORT,
    }


class Calibration:
    """Keep the fastest midpoint per five valid requests and expire it after four hours."""

    def __init__(self, path: Path, now: int):
        self.path = path
        self.points = deque()
        self.offset = None
        self.restore_error = None
        try:
            saved = json.loads(path.read_text()) if path.exists() else {}
            if saved.get("transport") == TRANSPORT:
                for t, lo, hi, server in saved["points"]:
                    if (
                        all(type(x) is int for x in (t, lo, hi, server))
                        and now - FOUR_HOURS <= t <= now
                        and lo <= hi <= t
                        and 0 <= hi - lo <= 1501
                        and (not self.points or t > self.points[-1][0])
                    ):
                        self.points.append((t, lo, hi, server))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            self.points.clear()
            self.restore_error = type(exc).__name__
        self.refresh()

    def refresh(self):
        self.offset = (
            (
                self.points[-1][0],
                median((lo + hi) / 2 - server for _, lo, hi, server in self.points),
            )
            if self.points
            else None
        )

    def at(self, now):
        before = len(self.points)
        while self.points and self.points[0][0] < now - FOUR_HOURS:
            self.points.popleft()
        while self.points and self.points[-1][0] > now:
            self.points.pop()
        if before != len(self.points):
            self.refresh()
        return self.offset

    def record(self, measurements, now):
        self.at(now)
        if len(measurements) != 5 or any(
            m.get("transport") != TRANSPORT for m in measurements
        ):
            return None
        selected = min(measurements, key=lambda m: m["until_ms"] - m["from_ms"])
        self.points.append(
            (now, selected["from_ms"], selected["until_ms"], selected["server_ms"])
        )
        self.refresh()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {"transport": TRANSPORT, "points": list(self.points)}, allow_nan=False
            )
        )
        tmp.replace(self.path)
        return selected
