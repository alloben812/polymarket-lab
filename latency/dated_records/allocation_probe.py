"""Compare current allocation of the 12 sealed 00:30 UTC files and dense copies, on one volume."""

import argparse
from datetime import datetime
import hashlib
import json
import os
import plistlib
import subprocess
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from latency.disk_policy import RECORDER_STOP
from latency.disk_usage import allocated_bytes
from latency.tape_sweep.fetch import exclusion_until
from .recorder import ROOT, ROTATE_NS, S
from .service import LOCAL_LIMIT
from .storage_hour import DEFAULT_START, HOUR, iso, measure

MAX_BYTES = (
    16 * 1024 * 1024
)  # Bounded single dense write on the measured ~1.2 MB segments.
MIN_FREE = 2_000_000_000
GUARD_RESERVE = 12_000_000
PROPOSED_LIMIT = 6_000_000_000  # Scenario only; no change to the actual recorder limit.


def observation(stat):
    return dict(
        bytes=stat.st_size,
        allocated_bytes=stat.st_blocks * 512,
        mtime_ns=stat.st_mtime_ns,
    )


def guard(root, need):
    if exclusion_until(time.time(), safety=65):
        raise RuntimeError("protected_macro_window")
    if (root / "STOP").exists() or (root / "recorder" / "STOP").exists():
        raise RuntimeError("operator_stop")
    if shutil.disk_usage(root).free < MIN_FREE + need:
        raise RuntimeError("insufficient_free_space")


def measure_copy(source, target, expected_sha):
    start = time.time_ns()
    # No clone/reflink/copyfile operation: read the sealed bytes and write them into a new inode.
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), "rb") as inp:
        before = os.fstat(inp.fileno())
        if not 0 < before.st_size <= MAX_BYTES:
            raise ValueError("source size cap")
        data = inp.read(MAX_BYTES + 1)
        if (
            len(data) != before.st_size
            or hashlib.sha256(data).hexdigest() != expected_sha
        ):
            raise ValueError("sealed source digest mismatch")
        owned = False
        try:
            with target.open("xb", buffering=0) as out:
                owned = True
                created = os.fstat(out.fileno())
                if created.st_dev != before.st_dev or created.st_ino == before.st_ino:
                    raise ValueError(
                        "copy must be a different inode on the same volume"
                    )
                view = memoryview(data)
                while view:
                    n = out.write(view)
                    if not n:
                        raise IOError("short dense write")
                    view = view[n:]
                os.fsync(out.fileno())
            with target.open("rb") as dense:
                clone_sha = hashlib.file_digest(dense, "sha256").hexdigest()
                cp = os.fstat(dense.fileno())
            inp.seek(0)
            after_sha = hashlib.file_digest(inp, "sha256").hexdigest()
            after = source.stat(follow_symlinks=False)
            if (
                clone_sha != after_sha
                or after_sha != expected_sha
                or cp.st_size != before.st_size
                or (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                != (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            ):
                raise ValueError(
                    "source identity or contents changed during comparison"
                )
            return dict(
                file=source.name,
                checked_from_utc=iso(start),
                checked_until_utc=iso(time.time_ns()),
                source_before=observation(before),
                source_after=observation(after),
                dense_after_fsync_and_reopen=observation(cp),
                source_before_sha256=expected_sha,
                copy_sha256=clone_sha,
                source_after_sha256=after_sha,
                same_volume=True,
                distinct_inodes=True,
            )
        finally:
            if owned:
                target.unlink(missing_ok=True)


def filesystem(root):
    # Only retain filesystem type and allocation size from local tools.
    device = (
        subprocess.check_output(["/bin/df", "-P", str(root)], text=True)
        .splitlines()[-1]
        .split()[0]
    )
    info = plistlib.loads(
        subprocess.check_output(["/usr/sbin/diskutil", "info", "-plist", device])
    )
    return dict(
        type=info.get("FilesystemType"),
        allocation_block_bytes=info.get("VolumeAllocationBlockSize"),
        statvfs_fragment_size=os.statvfs(root).f_frsize,
    )


def measure_hour(root):
    start = (
        int(datetime.fromisoformat(DEFAULT_START.replace("Z", "+00:00")).timestamp())
        * S
    )
    now = time.time_ns()
    if now < start + HOUR:
        raise RuntimeError("awaiting_01:30_UTC_and_all_12_closed_slots")
    guard(root, 0)
    result = measure(root / "recorder", start, now=now)
    if not result["all_12_boundaries_sealed"]:
        raise RuntimeError("incomplete_12_sealed_slots")
    rows = []
    with TemporaryDirectory(dir=root, prefix=".allocation-probe-") as folder:
        tmp = Path(folder) / "one-segment.tmp"
        for slot in result["slots"]:
            files = [
                f for f in slot["sealed_files"] if f["format"] == "lossless_columns"
            ]
            if len(files) != 1:
                raise ValueError(
                    "expected exactly one sealed new-format segment per slot"
                )
            source = root / "recorder" / "segments" / files[0]["file"]
            need = 2 * source.stat().st_size + 65_536
            guard(root, need)
            if (
                allocated_bytes(root) + need >= LOCAL_LIMIT - GUARD_RESERVE
                or allocated_bytes(root.parent) + need >= RECORDER_STOP
            ):
                raise RuntimeError("research_disk_guard")
            rows.append(measure_copy(source, tmp, files[0]["sha256"]))
    used = allocated_bytes(
        root
    )  # Current real quota use, after all temporary files disappeared.
    unit = dict(
        logical=sum(r["source_before"]["bytes"] for r in rows),
        original_before=sum(r["source_before"]["allocated_bytes"] for r in rows),
        original_after=sum(r["source_after"]["allocated_bytes"] for r in rows),
        dense_copy=sum(
            r["dense_after_fsync_and_reopen"]["allocated_bytes"] for r in rows
        ),
    )
    horizon = {k: v * 24 * 14 for k, v in unit.items()}
    return dict(
        filesystem=filesystem(root),
        window_start_utc=iso(start),
        window_end_exclusive_utc=iso(start + HOUR),
        closed_slots=len(rows),
        elapsed_wall_seconds=12 * ROTATE_NS // S,
        measured_at_utc=iso(time.time_ns()),
        byte_unit="decimal bytes; allocated = st_blocks * 512; full elapsed UTC hour denominator",
        current_directory_allocated_bytes=used,
        current_limit_bytes=LOCAL_LIMIT,
        scenario_limit_bytes=PROPOSED_LIMIT,
        guard_reserve_bytes=GUARD_RESERVE,
        source_and_dense_bytes=unit,
        projected_additional_segment_bytes_per_14_days=horizon,
        remaining_under_6GB_guard_after_14_more_days_other_files_constant={
            k: PROPOSED_LIMIT - GUARD_RESERVE - used - horizon[k]
            for k in ("original_after", "dense_copy")
        },
        scope="Observation on this filesystem after fsync and reopen. One temporary copy at a time. No storage-profile change. Other files, filesystem changes, and future traffic may change the projection.",
        rows=rows,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args()
    print(json.dumps(measure_hour(ROOT), indent=2))
