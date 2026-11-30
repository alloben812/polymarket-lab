"""Local receipts for immutable ranges, completed archive hours and daily decisions."""

from datetime import datetime
from decimal import Decimal
import gzip
import hashlib
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile


def object_sha(doc):
    return sha256(
        json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def file_sha(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def encode(value):
    if isinstance(value, bytes):
        return {"$binary": value.hex()}
    if isinstance(value, Decimal):
        return {"$decimal": str(value)}
    if isinstance(value, datetime) and value.utcoffset() is not None:
        return {"$timestamp": value.isoformat()}
    raise TypeError("unsupported archive field " + type(value).__name__)


def decode(value):
    if len(value) == 1:
        if "$binary" in value:
            return bytes.fromhex(value["$binary"])
        if "$decimal" in value:
            return Decimal(value["$decimal"])
        if "$timestamp" in value:
            return datetime.fromisoformat(value["$timestamp"])
    return value


def write_gzip(path, records):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = None
    count = 0
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, suffix=".writing", delete=False
        ) as sink:
            tmp = Path(sink.name)
            with gzip.GzipFile(
                filename="", fileobj=sink, mode="wb", mtime=0, compresslevel=3
            ) as writer:
                for obj in records:
                    writer.write(
                        json.dumps(
                            obj,
                            sort_keys=True,
                            separators=(",", ":"),
                            allow_nan=False,
                            default=encode,
                        ).encode()
                        + b"\n"
                    )
                    count += 1
            sink.flush()
            os.fsync(sink.fileno())
        os.replace(tmp, path)
        return count
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


class RangeCache:
    """At most 256 MB of recent immutable HTTP ranges. Receipts pin source and payload."""

    def __init__(self, root, *, cap=256_000_000):
        self.root = root
        self.cap = cap
        self.root.mkdir(parents=True, exist_ok=True)
        self.used = sum(p.stat().st_size for p in self.root.glob("*.part"))
        self.hits = self.misses = 0

    def get(self, url, span, fetch):
        key = object_sha([url, span])
        path = self.root / (key + ".part")
        if path.exists():
            data = path.read_bytes()
            if (
                len(data) != 64 + span[1] - span[0] + 1
                or sha256(data[64:]).hexdigest().encode() != data[:64]
            ):
                raise ValueError("local immutable range checksum mismatch")
            self.hits += 1
            return data[64:]
        self.misses += 1
        data = fetch()
        required = len(data) + 64
        if required > self.cap:
            return data
        if self.used + required > self.cap:
            for old in sorted(
                self.root.glob("*.part"), key=lambda p: p.stat().st_mtime_ns
            ):
                self.used -= old.stat().st_size
                old.unlink()
                if self.used + required <= self.cap * 0.85:
                    break
        tmp = path.with_suffix(".writing")
        tmp.write_bytes(sha256(data).hexdigest().encode() + data)
        tmp.replace(path)
        self.used += required
        return data


def hour_records(events):
    for cid, rows in sorted(events.items()):
        for row in rows:
            yield [cid.hex(), row]


def checkpoint_hour(root, day, label, identity, read):
    from latency.run import write_json
    from .net import protect

    folder = root / "hours" / str(day)
    folder.mkdir(exist_ok=True, parents=True)
    ledger = folder / (label + ".json")
    tape = folder / (label + ".jsonl.gz")
    if ledger.exists():
        note = json.loads(ledger.read_bytes())
        if (
            note.pop("receipt_sha256") != object_sha(note)
            or note["identity"] != identity
            or note["file"] != tape.name
            or file_sha(tape) != note["sha256"]
        ):
            raise ValueError("semantic hour checkpoint mismatch: " + label)
        events = {}
        n = 0
        with gzip.open(tape, "rt") as saved:
            for line in saved:
                cid, row = json.loads(line, object_hook=decode)
                events.setdefault(bytes.fromhex(cid), []).append(row)
                n += 1
        if n != note["event_rows"]:
            raise ValueError("semantic hour checkpoint row count mismatch")
        pairs = {bytes.fromhex(c): tuple(v) for c, v in note["pairs"].items()}
        return events, pairs, note["archive"], True
    events, pairs, info = read()
    protect()
    n = write_gzip(tape, hour_records(events))
    note = dict(
        hour=label,
        day=str(day),
        identity=identity,
        file=tape.name,
        sha256=file_sha(tape),
        event_rows=n,
        pairs={c.hex(): list(v) for c, v in pairs.items()},
        archive=info,
    )
    write_json(ledger, {**note, "receipt_sha256": object_sha(note)})
    return events, pairs, info, False
