"""Read only pinned Parquet column ranges, retaining completed bytes for restart."""

import hashlib
import io
import json
import os
from pathlib import Path
import re
import time
import struct

import pyarrow.parquet as pq
from .source import CHUNK, digest, disk, permitted, ARCHIVE, ROOT, Retry, Pause


class Cache:
    def __init__(self, root, wire, hour):
        self.root = root
        self.wire = wire
        self.path = root / "ranges"
        self.path.mkdir(exist_ok=True)
        self.last_guard = 0
        evidence = root / "evidence"
        evidence.mkdir(exist_ok=True)
        self.receipt = evidence / (hour + ".jsonl")
        self.trace = (
            {tuple(json.loads(line)) for line in self.receipt.read_text().splitlines()}
            if self.receipt.exists()
            else set()
        )
        if not self.receipt.exists():
            # Authenticate bytes preserved by the original blind print pass even
            # when its first groups predate the per-range receipt implementation.
            prior = sorted(
                (p.stem, p.read_bytes()[:64].decode())
                for p in self.path.glob("*.range")
            )
            if prior and not any(evidence.glob("*.jsonl")):
                (evidence / (hour + ".bootstrap-keys.json")).write_text(
                    json.dumps(prior)
                )
            self.receipt.touch()
        self.digests = {}

    def room(self):
        if time.monotonic() - self.last_guard < 12:
            return
        lst = [
            (p.stat().st_mtime, p.stat().st_size, p) for p in self.path.glob("*.range")
        ]
        size = sum(n for _, n, _ in lst)
        if size > 850_000_000:
            for _, n, p in sorted(lst):
                if size < 700_000_000:
                    break
                p.unlink()
                size -= n
        disk(self.root, 10 * CHUNK)
        self.last_guard = time.monotonic()

    def span(self, url, source_sha, total, lo, hi):
        permitted(self.root)
        self.room()
        if not 0 <= lo < hi <= total:
            raise ValueError("unsafe Parquet span")
        key = digest(f"{source_sha}/{total}/{lo}/{hi}".encode())
        target = self.path / (key + ".range")
        if target.exists():
            raw = target.read_bytes()
            checksum, body = raw[:64].decode(), raw[64:]
            if len(body) != hi - lo or digest(body) != checksum:
                target.unlink()
                raise Retry("local byte range failed its checksum")
        else:
            local = self.root / "raw" / (source_sha + ".parquet")
            prefix = self.root / "raw" / (source_sha + ".prefix.json")
            if local.exists():
                if source_sha not in self.digests:
                    with local.open("rb") as f:
                        self.digests[source_sha] = hashlib.file_digest(
                            f, "sha256"
                        ).hexdigest()
                if self.digests[source_sha] != source_sha:
                    raise ValueError("invalid complete local object")
                with local.open("rb") as f:
                    f.seek(lo)
                    body = f.read(hi - lo)
            elif (
                prefix.exists()
                and (proof := json.loads(prefix.read_bytes()))["length"] >= hi
            ):
                rawfile = self.root / "raw" / (source_sha + ".part")
                if source_sha not in self.digests:
                    with rawfile.open("rb") as f:
                        self.digests[source_sha] = hashlib.file_digest(
                            f, "sha256"
                        ).hexdigest()
                if self.digests[source_sha] != proof["prefix_sha256"]:
                    raise ValueError("saved prefetch prefix changed")
                with rawfile.open("rb") as f:
                    f.seek(lo)
                    body = f.read(hi - lo)
            else:
                body = self.wire.get(url, hi - lo, (lo, hi - 1, total))
            checksum = digest(body)
            tmp = target.with_suffix(".tmp")
            tmp.write_bytes(checksum.encode() + body)
            tmp.replace(target)
        record = (source_sha, lo, hi, checksum)
        if record not in self.trace:
            with self.receipt.open("a") as sink:
                sink.write(json.dumps(record, separators=(",", ":")) + "\n")
            self.trace.add(record)
        return body

    def get(self, url, sha, total, lo, hi):
        if hi - lo > 160_000_000:
            raise Pause("memory_guard")
        return b"".join(
            self.span(url, sha, total, a, min(a + CHUNK, hi))
            for a in range(lo, hi, CHUNK)
        )


class Sparse(io.RawIOBase):
    def __init__(self, cache, url, sha, length):
        self.cache, self.url, self.sha, self.size = cache, url, sha, length
        self.pos = 0

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def readable(self):
        return True

    def seekable(self):
        return True

    def read(self, amount=-1):
        end = self.size if amount < 0 else min(self.pos + amount, self.size)
        if self.pos >= end:
            return b""
        raw = self.cache.get(self.url, self.sha, self.size, self.pos, end)
        self.pos = end
        return raw


def open_part(cache, h, spec):
    size = spec["size"]
    sha = spec["sha256"]
    url = ARCHIVE + "/" + h[:10] + "/" + h[11:] + "/" + spec["file"]
    pointer = cache.root / "manifests" / (sha + ".lfs")
    if not pointer.exists():
        raw = cache.wire.get(url.replace("/resolve/", "/raw/"), 512)
        pat = rb"version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)\n?"
        m = re.fullmatch(pat, raw)
        if not m or m[1].decode() != sha or int(m[2]) != size:
            raise ValueError("manifest does not match immutable LFS pointer")
        temp = pointer.with_suffix(".tmp")
        temp.write_bytes(raw)
        temp.replace(pointer)
    tail = cache.get(url, sha, size, size - 8, size)
    count, magic = struct.unpack("<I4s", tail)
    if magic != b"PAR1" or not 0 < count < 8_000_000:
        raise ValueError("invalid parquet footer")
    footer = cache.get(url, sha, size, size - count - 8, size - 8)
    meta = pq.ParquetFile(io.BytesIO(b"PAR1" + footer + tail)).metadata
    if meta.num_row_groups != spec["row_groups"]:
        raise ValueError("different row-group count")
    return pq.ParquetFile(
        Sparse(cache, url, sha, size), metadata=meta, pre_buffer=False, buffer_size=0
    )
