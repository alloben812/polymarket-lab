"""One polite, pinned public reader for Gamma and archive data."""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from pathlib import Path
import time
import os
import re
import subprocess
from latency.disk_policy import RECORDER_STOP
import gzip
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from latency.tape_sweep.fetch import exclusion_until

from latency.book_gate.preflight import REVISION as ORIGINAL_REVISION

ARCHIVE_REVISION = os.environ.get("PMLAB_C10_REVISION", ORIGINAL_REVISION)
if not re.fullmatch(r"[0-9a-f]{40}", ARCHIVE_REVISION):
    raise ValueError("C-10 requires an immutable 40-digit archive revision")
DATA_ROOT = Path(__file__).resolve().parents[1] / "data"
BASE = DATA_ROOT / "lead3-archive"
DATA = (
    BASE
    if ARCHIVE_REVISION == ORIGINAL_REVISION
    else BASE / "reruns" / ARCHIVE_REVISION
)
USER_AGENT = "research-probe/1.0"


_last_disk_check = 0.0


def protect():
    global _last_disk_check
    if time.monotonic() - _last_disk_check > 60 and DATA_ROOT.exists():
        while (
            int(
                subprocess.check_output(
                    ["du", "-sk", str(DATA_ROOT)], text=True
                ).split()[0]
            )
            * 1024
            >= RECORDER_STOP
        ):
            time.sleep(30)
        _last_disk_check = time.monotonic()
    while end := exclusion_until(time.time(), safety=20):
        time.sleep(min(10, max(1, end - time.time())))


class Reader:
    def __init__(self, mib_s=1.0, interval=0.6):
        self.mib_s = mib_s
        self.interval = interval
        self.next = 0.0
        self.bytes = 0
        self.requests = 0
        self.progress = lambda url: None
        self.last_tick = 0.0

    def fetch(self, url, limit, byte_range=None):
        start, end, size = byte_range if byte_range else (0, 0, 0)
        for attempt in range(3):
            protect()
            time.sleep(max(0, self.next - time.monotonic()))
            headers = {
                "User-Agent": USER_AGENT,
                "Accept-Encoding": "gzip"
                if url.startswith("https://gamma-api.polymarket.com/")
                else "identity",
            }
            if byte_range:
                headers["Range"] = f"bytes={start}-{end}"
            self.requests += 1
            self.next = time.monotonic() + self.interval
            try:
                with urlopen(Request(url, headers=headers), timeout=30) as response:
                    if byte_range:
                        content_range = response.headers.get("Content-Range", "")
                        prefix = f"bytes {start}-{end}/"
                        total = content_range.removeprefix(prefix)
                        if (
                            response.status != 206
                            or not content_range.startswith(prefix)
                            or not total.isdecimal()
                            or (size is not None and int(total) != size)
                        ):
                            raise ValueError("server failed exact range request")
                        self.range_total = int(total)
                    data = bytearray()
                    while True:
                        protect()
                        tick = time.monotonic()
                        part = response.read(min(limit + 1 - len(data), 131072))
                        if not part:
                            break
                        self.bytes += len(part)
                        if time.monotonic() - self.last_tick >= 20:
                            self.progress(url)
                            self.last_tick = time.monotonic()
                        data.extend(part)
                        if len(data) > limit:
                            raise ValueError("object exceeds specified size")
                        time.sleep(
                            max(
                                0,
                                len(part) / (self.mib_s * 1048576)
                                - (time.monotonic() - tick),
                            )
                        )
                    if byte_range and len(data) != end - start + 1:
                        raise ValueError("short archive range")
                    if response.headers.get("Content-Encoding") == "gzip":
                        with gzip.GzipFile(fileobj=BytesIO(data)) as gz:
                            expanded = gz.read(limit + 1)
                        if len(expanded) > limit:
                            raise ValueError("decompressed response exceeds limit")
                        return expanded
                    return bytes(data)
            except HTTPError as exc:
                if exc.code == 429:
                    self.interval *= 2
                    self.mib_s = max(0.05, self.mib_s / 2)
                    retry = exc.headers.get("Retry-After", "")
                    pause = (
                        int(retry)
                        if retry.isdecimal()
                        else (
                            (
                                parsedate_to_datetime(retry) - datetime.now(UTC)
                            ).total_seconds()
                            if retry
                            else 0
                        )
                    )
                    self.next = time.monotonic() + max(90, self.interval, pause)
                    time.sleep(max(0, self.next - time.monotonic()))
                elif exc.code not in (408, 500, 502, 503, 504):
                    raise
                if attempt == 2:
                    raise
            except (TimeoutError, ConnectionError, URLError, IncompleteRead):
                if attempt == 2:
                    raise
            self.next = max(self.next, time.monotonic() + 2 ** (attempt + 1))
