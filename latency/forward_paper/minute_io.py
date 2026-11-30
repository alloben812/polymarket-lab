"""Read and write forward-paper minute files. Export a sealed minute for the frozen verdict."""

import argparse
from contextlib import contextmanager
import gzip
import io
import os
from pathlib import Path
import re
import shutil
from tempfile import NamedTemporaryFile
import time

MINUTE_NAME = re.compile(r"(\d+)(?:\.(\d+))?\.jsonl\.(gz|zst)")


def minute_id(path):
    match = MINUTE_NAME.fullmatch(path.name)
    if not match:
        raise ValueError(f"unexpected minute filename: {path.name}")
    return int(match[1]), match[2]


def minute_files(raw_dir):
    files = sorted(p for p in raw_dir.glob("*.jsonl.*") if p.suffix in {".gz", ".zst"})
    seen = set()
    for path in files:
        key = minute_id(path)
        if key in seen:
            raise ValueError(f"duplicate minute and session: {path.name}")
        seen.add(key)
    return files


def open_minute(raw_dir, minute, session, codec):
    if codec not in {"gzip6", "zstd12"}:
        raise ValueError(f"unknown minute codec: {codec}")
    base = f"{minute}.{session}.jsonl."
    suffix, other = ("gz", "zst") if codec == "gzip6" else ("zst", "gz")
    if (raw_dir / (base + other)).exists():
        raise ValueError("this minute and session already use another codec")
    path = raw_dir / (base + suffix)
    if codec == "gzip6":
        return gzip.open(path, "at", compresslevel=6, encoding="utf-8")
    import zstandard

    compressor = zstandard.ZstdCompressor(level=12, write_checksum=True)
    return zstandard.open(path, "at", cctx=compressor, encoding="utf-8")


def _zstd_blocks(source):
    import zstandard

    decoder = None
    complete_frame = False
    try:
        while block := source.read(16 * 1024):
            while block:
                if decoder is None:
                    decoder = zstandard.ZstdDecompressor().decompressobj()
                output = decoder.decompress(block)
                block = decoder.unused_data
                if decoder.eof:
                    decoder = None
                    complete_frame = True
                if output:
                    yield output
    except zstandard.ZstdError as exc:
        raise ValueError(f"invalid zstd minute: {source.name}") from exc
    if decoder is not None or not complete_frame:
        raise EOFError(f"unfinished zstd frame: {source.name}")


class _BlockReader(io.RawIOBase):
    """Expose verified decoded blocks to the standard buffered binary reader."""

    def __init__(self, blocks):
        self.blocks = blocks
        self.pending = memoryview(b"")

    def readable(self):
        return True

    def readinto(self, buffer):
        if not self.pending:
            self.pending = memoryview(next(self.blocks, b""))
        size = min(len(buffer), len(self.pending))
        buffer[:size] = self.pending[:size]
        self.pending = self.pending[size:]
        return size


@contextmanager
def read_minute(path):
    minute_id(path)
    if not path.stat().st_size:
        raise EOFError(f"empty minute file: {path.name}")
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as stream:
            yield stream
    else:
        with (
            path.open("rb") as source,
            io.BufferedReader(_BlockReader(_zstd_blocks(source))) as stream,
        ):
            yield stream


def export_minute(source, destination, *, now_ms=None):
    minute, _ = minute_id(source)
    if now_ms is None:
        now_ms = time.time_ns() // 1_000_000
    if minute >= now_ms // 60_000 - 1:
        raise ValueError(
            "export requires a sealed minute before the recorder's safety margin"
        )
    if destination.parent.resolve() == source.parent.resolve():
        raise ValueError("use a separate export directory")
    if not destination.name.endswith((".jsonl", ".jsonl.gz")):
        raise ValueError("export destination must end in .jsonl or .jsonl.gz")
    before = source.stat()
    with NamedTemporaryFile(
        dir=destination.parent, prefix=".minute-export-", delete=False
    ) as tmp:
        name = tmp.name
        try:
            with read_minute(source) as lines:
                if destination.suffix == ".gz":
                    with gzip.GzipFile(
                        filename="", mode="wb", fileobj=tmp, compresslevel=6, mtime=0
                    ) as target:
                        shutil.copyfileobj(lines, target)
                else:
                    shutil.copyfileobj(lines, tmp)
            after = source.stat()
            if (before.st_ino, before.st_mtime_ns, before.st_size) != (
                after.st_ino,
                after.st_mtime_ns,
                after.st_size,
            ):
                raise ValueError("minute changed during export")
            tmp.flush()
            os.link(
                name, destination
            )  # Publish only the complete file and never overwrite an earlier export.
        finally:
            os.unlink(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["export"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export_minute(args.source, args.destination)


if __name__ == "__main__":
    main()
