"""Immutable protocol inputs, shared archive policy and resumable Parquet acquisition."""

from http.client import IncompleteRead
import gzip
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from latency.book_gate.part_b_net import BASE_RATE, load, save, transfer_lock
from latency.book_gate.preflight import ROOT as ARCHIVE, REVISION, DATASET
from latency.disk_policy import RECORDER_STOP
from latency.run import DATA, write_json
from latency.tape_sweep.fetch import exclusion_until, retry_after

ROOT = DATA / "round1_fade"
HERE = Path(__file__).resolve().parent
COMMIT = "8edb6db"
STUDY = "studies/gaps/round1"
PINS = {
    "COMMON.md": "1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38",
    "r02_soccer_fade_hold/protocol.md": "fbee09480622ff6e1f7eb508b6851c22d1fe0eb1c4de915c0712fdf2dc327bb3",
    "r02_soccer_fade_hold/fresh_hours.txt": "b97968b7ee7f783eef57edeaea0e9e199ac8d64f4198aa9c17b32260f113993e",
}
CHUNK = 1024**2
LOCAL_CAP = 2_000_000_000


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned(path):
    return subprocess.check_output(["git", "show", f"{COMMIT}:{path}"], cwd=HERE)


def hours():
    for path, checksum in PINS.items():
        if digest(pinned(STUDY + "/" + path)) != checksum:
            raise ValueError("registered protocol digest mismatch")
    raw = (HERE / "fresh_hours.txt").read_bytes()
    if digest(raw) != PINS["r02_soccer_fade_hold/fresh_hours.txt"]:
        raise ValueError("work list differs from frozen order")
    order = raw.decode().splitlines()
    if len(set(order)) != 1048 or order != sorted(
        order, key=lambda h: hashlib.sha1(h.encode()).digest()
    ):
        raise ValueError("invalid candidate list")
    return order


class Pause(Exception):
    """A local stop, protected window or retry deadline; no read was completed."""


class Retry(Exception):
    """One actual remote fetch failed; caller records attempt against its object."""


def disk(root, additional=0):
    used = int(subprocess.check_output(["du", "-sk", str(root)]).split()[0]) * 1024
    shared = int(subprocess.check_output(["du", "-sk", str(DATA)]).split()[0]) * 1024
    if (
        used + additional >= LOCAL_CAP
        or shared + additional >= RECORDER_STOP
        or shutil.disk_usage(root).free < 2_000_000_000 + additional
    ):
        raise Pause("disk_guard")


def permitted(root):
    if (root / "STOP").exists():
        raise Pause("local_stop")
    if exclusion_until(time.time(), safety=65):
        raise Pause("protected_macro_window")


class Wire:
    def __init__(self, root, update):
        self.root, self.update = root, update
        self.requests = self.bytes = 0

    def get(self, url, limit, span=None):
        host = urlsplit(url).hostname
        if urlsplit(url).scheme != "https" or host not in (
            "gamma-api.polymarket.com",
            "huggingface.co",
        ):
            raise ValueError("unrecognized public endpoint")
        headers = {
            "User-Agent": "research-probe/1.0",
            "Accept-Encoding": "gzip" if host.startswith("gamma-") else "identity",
        }
        if span:
            lo, hi, total = span
            if not (0 <= lo <= hi < total and hi - lo + 1 <= limit):
                raise ValueError("bad range")
            headers["Range"] = f"bytes={lo}-{hi}"
        while True:
            permitted(self.root)
            with transfer_lock(DATA):
                permitted(self.root)
                policy = load(DATA)
                state = policy.setdefault(host, {})
                if state.get("stop"):
                    raise PermissionError(host + ": " + state["stop"])
                now = time.time()
                gap = max(
                    state.get("interval", 1), 2.1 if host.startswith("gamma-") else 1.0
                )
                wait = max(state.get("not_before", 0), state.get("last", 0) + gap) - now
                if wait <= 0:
                    state.update(last=now, last_task="rnd1-02")
                    if host.startswith("gamma-"):
                        state["interval"] = gap
                    save(DATA, policy)
                    self.requests += 1
                    self.update(
                        host=host, requests=self.requests, network_bytes=self.bytes
                    )
                    try:
                        with urlopen(Request(url, headers=headers), timeout=20) as r:
                            if span and (
                                r.status != 206
                                or r.headers.get("Content-Range")
                                != f"bytes {lo}-{hi}/{total}"
                            ):
                                raise ValueError("incorrect content range")
                            if not span and r.status != 200:
                                raise ValueError("unexpected response")
                            data = bytearray()
                            while True:
                                permitted(self.root)
                                then = time.monotonic()
                                piece = r.read(min(65536, limit + 1 - len(data)))
                                if not piece:
                                    break
                                data.extend(piece)
                                self.bytes += len(piece)
                                if len(data) > limit:
                                    raise ValueError("oversize response")
                                time.sleep(
                                    max(
                                        0,
                                        len(piece)
                                        / min(BASE_RATE, state.get("rate", BASE_RATE))
                                        - (time.monotonic() - then),
                                    )
                                )
                            if span and len(data) != hi - lo + 1:
                                raise Retry("short_range")
                            if r.headers.get("Content-Encoding", "").lower() == "gzip":
                                if span:
                                    raise ValueError("compressed archive range")
                                with gzip.GzipFile(fileobj=BytesIO(data)) as z:
                                    plain = z.read(limit + 1)
                                if len(plain) > limit:
                                    raise ValueError("oversize expanded response")
                                return plain
                            return bytes(data)
                    except HTTPError as exc:
                        if exc.code in (401, 403):
                            state["stop"] = "HTTP " + str(exc.code)
                            save(DATA, policy)
                            raise PermissionError(host + ": " + state["stop"]) from None
                        if exc.code == 429:
                            state["interval"] = 2 * gap
                            state["rate"] = (
                                min(BASE_RATE, state.get("rate", BASE_RATE)) / 2
                            )
                            state["not_before"] = time.time() + max(
                                90, retry_after(exc.headers, time.time())
                            )
                            if gap >= 5:
                                state["stop"] = "repeated 429 at interval >=5s"
                            save(DATA, policy)
                        raise Retry("HTTP " + str(exc.code)) from None
                    except (
                        IncompleteRead,
                        TimeoutError,
                        ConnectionError,
                        OSError,
                    ) as exc:
                        raise Retry(type(exc).__name__) from None
            time.sleep(min(5, max(0.02, wait)))


def manifest(root, wire, h):
    path = root / "manifests" / (h + ".json")
    if path.exists():
        proof = json.loads(path.read_bytes())
    else:
        from latency.book_gate.part_b_source import index

        # Use this worker's guarded transport for the listing and each range.
        wire.update(stage="reading_manifest", source_hour=h, file=h + ".manifest.json")
        _, doc, manifest_sha256, _ = index(SimpleNamespace(fetch=wire.get), h)
        files = [
            f
            for f in doc["files"]
            if f["role"] == "opening_state"
            or (
                f["role"] == "lean"
                and f["category"] == "sports"
                and not (f.get("sub_tag") == "cfb" or ".cfb." in f["file"])
            )
        ]
        if sum(f["role"] == "opening_state" for f in files) != 1:
            raise ValueError("missing opening_state")
        for f in files:
            if Path(f["file"]).name != f["file"] or not re.fullmatch(
                "[0-9a-f]{64}", f["sha256"]
            ):
                raise ValueError("invalid object descriptor")
        proof = dict(
            hour=h,
            archive_revision=REVISION,
            manifest_sha256=manifest_sha256,
            files=files,
        )
        path.parent.mkdir(exist_ok=True)
        write_json(path, proof)
    if proof["archive_revision"] != REVISION or proof["hour"] != h:
        raise ValueError("checkpoint identity")
    return proof


def parquet(root, wire, h, file):
    name = file["file"]
    total = file["size"]
    sha = file["sha256"]
    raw = root / "raw"
    raw.mkdir(exist_ok=True)
    path = raw / (sha + ".parquet")
    if path.exists():
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                raise ValueError("cached archive digest mismatch")
        return path
    temp = path.with_suffix(".part")
    offset = temp.stat().st_size if temp.exists() else 0
    disk(root, total - offset)
    if offset > total:
        raise ValueError("oversize partial archive object")
    base = ARCHIVE + "/" + h[:10] + "/" + h[11:] + "/" + name
    with temp.open("ab") as stream:
        while offset < total:
            hi = min(total, offset + CHUNK) - 1
            wire.update(
                stage="archive_download",
                file=name,
                object_bytes=offset,
                object_size=total,
                source_hour=h,
            )
            chunk = wire.get(base, hi - offset + 1, (offset, hi, total))
            stream.write(chunk)
            stream.flush()
            offset += len(chunk)
    with temp.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
            temp.unlink()
            raise Retry("archive object digest mismatch")
    temp.replace(path)
    return path
