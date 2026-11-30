"""Paced research-only HTTP transport shared by C-6(b) and C-11."""

import fcntl
import gzip
from io import BytesIO
import json
import os
import time
from contextlib import contextmanager
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from latency.tape_sweep.fetch import exclusion_until, retry_after

DATA = Path(__file__).resolve().parents[1] / "data"
POLICY = "archive-transfer-policy.json"
BASE_RATE = 384 * 1024
MAX_RANGE = 160 * 1024**2


def protect():
    while end := exclusion_until(time.time(), safety=60):
        time.sleep(min(15, max(0.1, end - time.time())))


@contextmanager
def transfer_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / "archive-transfer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def load(root):
    path = root / POLICY
    return json.loads(path.read_bytes()) if path.exists() else {}


def save(root, policy):
    path = root / POLICY
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(policy, sort_keys=True) + "\n")
    os.replace(tmp, path)


class Reader:
    def __init__(self, task="c6b", *, root=DATA, rate=BASE_RATE):
        self.root = Path(root)
        self.task = task
        self.rate = rate
        self.bytes = 0
        self.requests = 0
        self.range_total = None
        self.progress = lambda **kw: None
        self.next_report = 0.0
        if not 0 < rate <= 1024**2:
            raise ValueError("expected a bounded positive archive read rate")

    def fetch(self, url, limit, byte_range=None):
        host = urlsplit(url).netloc
        if urlsplit(url).scheme != "https" or host not in (
            "huggingface.co",
            "gamma-api.polymarket.com",
        ):
            raise ValueError("unrecognized research host")
        if not 0 < limit <= MAX_RANGE:
            raise ValueError("response exceeds memory bound")
        headers = {
            "User-Agent": "research-probe/1.0",
            "Accept-Encoding": "gzip"
            if host == "gamma-api.polymarket.com"
            else "identity",
        }
        if byte_range:
            lo, hi, size = byte_range
            if not (
                0 <= lo <= hi and hi - lo + 1 <= limit and (size is None or hi < size)
            ):
                raise ValueError("invalid archive range")
            headers["Range"] = f"bytes={lo}-{hi}"
        while True:
            protect()
            delay = 0
            with transfer_lock(self.root):
                policy = load(self.root)
                state = policy.setdefault(host, {})
                if state.get("stop"):
                    raise PermissionError(f"{host}: {state['stop']}")
                now = time.time()
                delay = (
                    max(
                        exclusion_until(now, safety=60),
                        state.get("not_before", 0),
                        state.get("last", 0) + state.get("interval", 1),
                    )
                    - now
                )
                if delay <= 0:
                    self.requests += 1
                    state.update(last=now, last_task=self.task)
                    save(self.root, policy)
                    try:
                        with urlopen(Request(url, headers=headers), timeout=25) as resp:
                            if byte_range:
                                prefix = f"bytes {lo}-{hi}/"
                                content = resp.headers.get("Content-Range", "")
                                suffix = content.removeprefix(prefix)
                                if (
                                    resp.status != 206
                                    or not content.startswith(prefix)
                                    or not suffix.isdecimal()
                                    or (size is not None and int(suffix) != size)
                                ):
                                    raise ValueError(
                                        "server returned a different byte range"
                                    )
                                self.range_total = int(suffix)
                            elif resp.status != 200:
                                raise ValueError("unexpected archive HTTP result")
                            b = bytearray()
                            rate = min(self.rate, state.get("rate", BASE_RATE))
                            while True:
                                if exclusion_until(time.time(), safety=60):
                                    break
                                started = time.monotonic()
                                piece = resp.read(min(65536, limit + 1 - len(b)))
                                if not piece:
                                    if byte_range and len(b) != hi - lo + 1:
                                        raise IncompleteRead(bytes())
                                    if resp.headers.get("Content-Encoding") == "gzip":
                                        with gzip.GzipFile(fileobj=BytesIO(b)) as z:
                                            plain = z.read(limit + 1)
                                        if len(plain) > limit:
                                            raise ValueError(
                                                "oversize expanded response"
                                            )
                                        return plain
                                    return bytes(b)
                                self.bytes += len(piece)
                                b.extend(piece)
                                if len(b) > limit:
                                    raise ValueError("oversize response")
                                if started >= self.next_report:
                                    self.progress(
                                        host=host,
                                        bytes=self.bytes,
                                        requests=self.requests,
                                    )
                                    self.next_report = started + 12
                                time.sleep(
                                    max(
                                        0,
                                        len(piece) / rate
                                        - (time.monotonic() - started),
                                    )
                                )
                    except HTTPError as e:
                        if e.code == 429:
                            old = state.get("interval", 1)
                            if old >= 5:
                                state["stop"] = (
                                    "repeated HTTP 429 at a request interval of at least five seconds"
                                )
                            state.update(
                                interval=old * 2,
                                rate=state.get("rate", BASE_RATE) / 2,
                                not_before=time.time()
                                + max(90, retry_after(e.headers, time.time())),
                                refusals_429=state.get("refusals_429", 0) + 1,
                            )
                        elif e.code == 403:
                            state["stop"] = "HTTP 403"
                        elif e.code not in (408, 500, 502, 503, 504):
                            raise
                        else:
                            state["not_before"] = time.time() + 30
                        save(self.root, policy)
                        if state.get("stop"):
                            raise PermissionError(f"{host}: {state['stop']}") from None
                    except (TimeoutError, ConnectionError, URLError, IncompleteRead):
                        state["not_before"] = time.time() + 15
                        save(self.root, policy)
            if delay > 0:
                time.sleep(min(15, delay))
