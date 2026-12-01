"""Actual sealed file lengths for one UTC hour. The disk subcommand is a separate live observation."""

import argparse
import io
from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
import time

import zstandard

from latency.disk_policy import DATA_LIMIT, RECORDER_STOP
from latency.disk_usage import allocated_bytes
from .recorder import ROOT, ROTATE_NS, S, entries
from .service import LOCAL_LIMIT

DEFAULT_START = "2026-12-01T00:30:00Z"
HOUR = 3600 * S


def iso(ns):
    return (
        datetime.fromtimestamp(ns // S, UTC).strftime("%Y-%m-%dT%H:%M:%S")
        + f".{ns % S:09d}Z"
    )


def digest(path):
    with path.open("rb") as inp:
        return file_digest(inp, "sha256").hexdigest()


def wire_format(path):
    with (
        path.open("rb") as inp,
        zstandard.ZstdDecompressor().stream_reader(
            inp, read_across_frames=True
        ) as stream,
    ):
        modern_header = False
        for index, line in enumerate(io.TextIOWrapper(stream)):
            doc = json.loads(line)
            if isinstance(doc, dict) and doc.get("column_block") == 1:
                return "lossless_columns"
            if index == 0 and isinstance(doc, list) and doc[0] == "header":
                if "markets" in doc[3]:
                    return "legacy_rows"
                modern_header = "market_count" in doc[3]
            if not modern_header:
                raise ValueError("unknown WS frame encoding")
    # pack_block emits singleton records unchanged. Without a multirecord block
    # the header alone cannot prove which payload encoding was in use.
    return "external_map_singletons_only"


def inspect_file(path):
    fmt = wire_format(path)
    first = last = None
    header = end = None
    witness = {}
    for kind, wall, _, payload in entries(path):
        if header is None and kind != "header" or end is not None:
            raise ValueError("bad sealed segment boundaries")
        if kind == "header":
            if header is not None or int(path.name.split(".")[0]) != wall:
                raise ValueError("mismatched segment header")
            header = payload
            start = wall
        elif kind in ("heartbeat", "frame"):
            if last is not None and wall < last:
                raise ValueError("reversed local receipt clock")
            first = first if first is not None else wall
            last = wall
            if kind == "frame" and header["session"] == start:
                for row in payload:
                    if row[0] == "s" and row[1] not in witness:
                        witness[row[1]] = wall
        elif kind == "end":
            end = payload
            close = wall
    if end is None or header is None:
        raise ValueError("missing end or header")
    if start == header["session"] and header["checkpoints"]:
        raise ValueError("unexpected books carried across a new connection")
    confirmed = end.get("confirmed_ns")
    if first is not None and (confirmed is None or confirmed < last):
        raise ValueError("last receipt outside confirmed range")
    stat = path.stat()
    return dict(
        file=path.name,
        format=fmt,
        bytes=stat.st_size,
        allocated_bytes=stat.st_blocks * 512,
        sha256=digest(path),
        start_ns=start,
        end_ns=close,
        first_wire_ns=first,
        last_wire_ns=last,
        confirmed_ns=confirmed,
        prior_receipt_ns=header.get("last_confirmed_ns"),
        reason=end["reason"],
        session=header["session"],
        market_count=header.get("market_count", len(header.get("markets", ()))),
        market_sha256=header["market_sha256"],
        opening_seeded=len(header["checkpoints"]),
        fresh_connection=header["session"] == start,
        missing_first_segment_seed_markets=(
            header.get("market_count", len(header.get("markets", ()))) - len(witness)
        )
        if start == header["session"]
        else None,
        initial_segment_seed_markets=len(witness)
        if start == header["session"]
        else None,
        first_canonical_seed_ns=min(witness.values(), default=None),
        last_initial_segment_seed_ns=max(witness.values(), default=None),
    )


def interval_ns(spans):
    total = 0
    edge = 0
    for a, b in sorted(spans):
        if b < a:
            raise ValueError("negative observation span")
        total += max(0, b - max(edge, a))
        edge = max(edge, b)
    return total


def linked_rotations(files):
    """Use both sealed files as witnesses of a continuous socket across a rotation."""
    links = {}
    for left, right in zip(files, files[1:]):
        if left["reason"] != "rotate":
            continue
        early, late = left["last_wire_ns"], right["first_wire_ns"]
        reason = None
        if right["session"] != left["session"]:
            reason = "different_socket"
        elif right["market_sha256"] != left["market_sha256"]:
            reason = "different_universe"
        elif right["start_ns"] // ROTATE_NS != left["start_ns"] // ROTATE_NS + 1:
            reason = "nonadjacent_slots"
        elif early is None or late is None or early > late:
            reason = "missing_or_reversed_receipt"
        elif early != right["prior_receipt_ns"] or late != right["start_ns"]:
            reason = "header_receipt_mismatch"
        elif left["confirmed_ns"] not in (early, late):
            reason = "trailer_receipt_mismatch"
        links[left["file"]] = dict(
            next_file=right["file"],
            last_wire_ns=early,
            next_wire_ns=late,
            verified=reason is None,
            issue=reason,
        )
    return links


def measure(home, start, *, now=None):
    if start % ROTATE_NS:
        raise ValueError("start must be a five-minute UTC boundary")
    now = time.time_ns() if now is None else now
    end = start + HOUR
    by_slot = defaultdict(list)
    ignored = []
    for path in sorted((home / "segments").glob("*.jsonl.zst*")):
        stamp = int(path.name.split(".")[0])
        if not start <= stamp < end:
            continue
        if path.suffix != ".zst":
            ignored.append(path.name)
            continue
        by_slot[(stamp - start) // ROTATE_NS].append(inspect_file(path))

    rotations = linked_rotations([f for i in sorted(by_slot) for f in by_slot[i]])

    def known_end(f):
        link = rotations.get(f["file"])
        if link:
            return link["next_wire_ns"] if link["verified"] else f["last_wire_ns"]
        return f["confirmed_ns"]

    slots = []
    all_files = []
    spans = []
    maps = {}
    closed_bins = 0
    for i in range(12):
        a = start + i * ROTATE_NS
        b = a + ROTATE_NS
        files = by_slot[i]
        new = [f for f in files if f["format"] == "lossless_columns"]
        # The current trailer records the incoming rotation packet. Older writers
        # sealed at the prior packet; only a matching next header proves the bridge.
        crossed = any(f["reason"] == "rotate" and (known_end(f) or 0) >= b for f in new)
        closed_bins += crossed
        for f in new:
            if f["first_wire_ns"] is not None:
                first = max(start, f["first_wire_ns"])
                confirmed = min(end, known_end(f))
                if first < confirmed:
                    spans.append((first, confirmed))
            sha = f["market_sha256"]
            if sha not in maps:
                mapping = home / "universes" / (sha + ".json.zst")
                raw = zstandard.ZstdDecompressor().decompress(mapping.read_bytes())
                if sha256(raw).hexdigest() != sha:
                    raise ValueError("universe mapping hash mismatch")
                map_stat = mapping.stat()
                maps[sha] = dict(
                    file=mapping.name,
                    bytes=map_stat.st_size,
                    allocated_bytes=map_stat.st_blocks * 512,
                    sha256=digest(mapping),
                )
        slots.append(
            dict(
                start_utc=iso(a),
                end_utc=iso(b),
                closed_new_format_boundary=crossed,
                sealed_new_bytes=sum(f["bytes"] for f in new),
                sealed_new_allocated_bytes=sum(f["allocated_bytes"] for f in new),
                sealed_files=files,
            )
        )
        all_files.extend(files)
    totals, allocated = Counter(), Counter()
    for f in all_files:
        totals[f["format"]] += f["bytes"]
        allocated[f["format"]] += f["allocated_bytes"]
    gaps = []
    path = home / "gaps.jsonl"
    if path.exists():
        with path.open() as f:
            for line in f:
                if not line.endswith("\n"):
                    continue
                g = json.loads(line)
                if (
                    g["kind"] == "gap_end"
                    and g["since_ns"] < end
                    and g["end_ns"] > start
                ):
                    gaps.append(
                        dict(
                            since_ns=max(start, g["since_ns"]),
                            end_ns=min(end, g["end_ns"]),
                            reason=g["reason"],
                        )
                    )
    measured = interval_ns(spans)
    # Only information through the last verified reception counts towards the observed rate.
    n = totals["lossless_columns"]
    elapsed = now >= end
    complete = elapsed and closed_bins == 12 and not ignored
    return dict(
        window_start_utc=iso(start),
        window_end_exclusive_utc=iso(end),
        state="all_12_intervals_sealed"
        if complete
        else "elapsed_incomplete"
        if elapsed
        else "in_progress",
        all_12_boundaries_sealed=complete,
        expected_slots=12,
        closed_new_format_slots=closed_bins,
        observed_new_format_seconds=measured / S,
        new_format_unobserved_seconds_in_elapsed_hour=(HOUR - measured) / S
        if complete
        else None,
        new_bytes_per_observed_second=n * S / measured if measured else None,
        new_bytes_per_elapsed_hour_second=n / 3600 if complete else None,
        sealed_new_format_bytes=n,
        # st_blocks in 512-byte units is current filesystem allocation. File hashes
        # identify the logical bytes and survive a copy with different allocation.
        sealed_new_allocated_bytes=allocated["lossless_columns"],
        legacy_tail_bytes=totals["legacy_rows"],
        legacy_tail_allocated_bytes=allocated["legacy_rows"],
        new_allocated_bytes_per_observed_second=allocated["lossless_columns"]
        * S
        / measured
        if measured
        else None,
        new_allocated_bytes_per_day_at_observed_rate=round(
            allocated["lossless_columns"] * 86400 * S / measured
        )
        if measured
        else None,
        new_allocated_bytes_per_elapsed_hour_second=allocated["lossless_columns"] / 3600
        if complete
        else None,
        new_allocated_bytes_per_day_at_elapsed_hour_rate=allocated["lossless_columns"]
        * 24
        if complete
        else None,
        projected_14_days_segment_allocated_bytes_at_elapsed_hour_rate=allocated[
            "lossless_columns"
        ]
        * 24
        * 14
        if complete
        else None,
        new_bytes_per_day_at_observed_rate=round(n * 86400 * S / measured)
        if measured
        else None,
        new_bytes_per_elapsed_3600_seconds=n if complete else None,
        new_bytes_per_day_at_elapsed_hour_rate=n * 24 if complete else None,
        projected_14_days_segment_bytes_at_elapsed_hour_rate=n * 24 * 14
        if complete
        else None,
        included_map_files=[maps[k] for k in sorted(maps)],
        other_unclassified_bytes=totals["external_map_singletons_only"],
        other_unclassified_allocated_bytes=allocated["external_map_singletons_only"],
        mapping_allocated_bytes_once=sum(m["allocated_bytes"] for m in maps.values()),
        mapping_bytes_once=sum(m["bytes"] for m in maps.values()),
        maps_in_rate=False,
        ignored_unsealed_files=ignored,
        documented_gap_ends=gaps,
        documented_gap_seconds=interval_ns((g["since_ns"], g["end_ns"]) for g in gaps)
        / S,
        rotation_links=rotations,
        slots=slots,
    )


def disk(root):
    used = allocated_bytes(root)
    global_used = allocated_bytes(root.parent)
    return dict(
        checked_utc=iso(time.time_ns()),
        quota_used_allocated_bytes=used,
        local_quota=LOCAL_LIMIT,
        headroom_to_local_guard_bytes=LOCAL_LIMIT - 12_000_000 - used,
        global_data_allocated_bytes=global_used,
        global_quota=DATA_LIMIT,
        headroom_to_global_guard_bytes=RECORDER_STOP - global_used,
        filesystem_free_bytes=shutil.disk_usage(root).free,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("segments", "disk"))
    cli.add_argument("--start", default=DEFAULT_START)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.action == "disk":
        result = disk(args.root)
    else:
        when = datetime.fromisoformat(args.start.replace("Z", "+00:00"))
        if when.utcoffset() is None:
            cli.error("start requires an explicit UTC offset")
        result = measure(args.root / "recorder", int(when.timestamp() * S))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
