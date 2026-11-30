"""Measure sealed UTC minute files and whole-file retention around recorded paper decisions."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
import gzip
import io
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time
import zlib

from latency.disk_policy import (
    DAILY_REPORT_THRESHOLD,
    DATA_LIMIT,
    FULL_RETENTION_DAYS,
    RECORDER_STOP,
)
from latency.sources.watcher import PROTECTED
from latency.forward_paper.minute_io import minute_files, minute_id, read_minute

DATA = Path(__file__).resolve().parents[1] / "data" / "forward-paper"
MINUTE = 60_000
BEFORE, AFTER = MINUTE, 15 * MINUTE
MIN_FREE = 1_000_000_000


def utc_ms(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() != UTC.utcoffset(stamp) or stamp.microsecond:
        raise ValueError("use UTC timestamps with whole seconds")
    return int(stamp.timestamp()) * 1000


def utc(stamp):
    return datetime.fromtimestamp(stamp / 1000, UTC).isoformat()


def decisions(data, start, end, scope):
    uri = (data / "decisions.sqlite").resolve().as_uri() + "?mode=ro"
    times = []
    pending = 0
    checks = Counter()
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for td, body in db.execute(
            "SELECT td,body FROM paper_records WHERE td>=? AND td<?", (start, end)
        ):
            row = json.loads(zlib.decompress(body))
            if row.get("type") == "decision" and row.get("lane", "paper") == "paper":
                if row["t_d"] != td:
                    raise ValueError("decision time disagrees with database index")
                state = row.get("status", "unknown")
                checks[state] += 1
                # Missing or unrecognised evidence stays protected in old stores.
                if scope == "all" or state not in ("not_by_price", "not_by_book"):
                    times.append(td)
        for (body,) in db.execute("SELECT row FROM paper_pending"):
            row = json.loads(body)
            if row.get("lane", "paper") == "paper" and start <= row["t_d"] < end:
                pending += 1
    return times, pending, checks


def compare_encodings(raw, codecs):
    encoded = gzip.compress(raw, compresslevel=6, mtime=0)
    if gzip.decompress(encoded) != raw:
        raise ValueError("gzip6 round trip changed the minute")
    sizes = {"gzip6": len(encoded)}
    for name, codec in codecs.items():
        encoded = codec.compress(raw)
        if codec.decompress(encoded, len(raw), asbytes=True) != raw:
            raise ValueError(f"{name} round trip changed the minute")
        sizes[name] = len(encoded)
    return sizes


def measure(
    data,
    start,
    end,
    decisions_from,
    decisions_until,
    now,
    *,
    compare_codecs=False,
    decision_scope="entries",
):
    if start >= end or start % MINUTE or end % MINUTE:
        raise ValueError("archive period must use increasing whole-minute boundaries")
    # Match the reporter's safety margin for producers reopening a previous minute.
    sealed_until = (now // MINUTE - 1) * MINUTE
    if end > sealed_until:
        raise ValueError("archive period extends into unsealed minutes")
    if decisions_from >= decisions_until:
        raise ValueError("the decision horizon must have increasing boundaries")
    needed_from, needed_until = start - AFTER, end + BEFORE
    read_from = max(needed_from, decisions_from)
    read_until = min(needed_until, decisions_until, sealed_until)
    if decision_scope not in ("entries", "all"):
        raise ValueError("unknown decision scope")
    times, pending, checks = decisions(data, read_from, read_until, decision_scope)
    kept_minutes = set()
    for td in times:
        # The window includes both endpoints. A file beginning at td+15m is retained.
        kept_minutes.update(range((td - BEFORE) // MINUTE, (td + AFTER) // MINUTE + 1))

    seen, sessions, horizon_seen = set(), set(), set()
    file_counts, byte_counts = Counter(), Counter()
    retained_files, retained_bytes = Counter(), Counter()
    protected_files, protected_bytes = Counter(), Counter()
    legacy = 0
    gaps = Counter()
    codecs = {}
    modeled = Counter()
    if compare_codecs:
        import pyarrow as pa

        if pa.__version__ != "20.0.0":
            raise ValueError("--compare-codecs requires pyarrow==20.0.0")
        codecs = {
            f"zstd{level}": pa.Codec("zstd", compression_level=level)
            for level in (9, 12)
        }
    for path in minute_files(data / "raw"):
        minute, session = minute_id(path)
        # Missing raw minutes limit what can be inferred even from an available decision DB.
        if needed_from <= minute * MINUTE < min(needed_until, sealed_until):
            horizon_seen.add(minute)
        if not start <= minute * MINUTE < end:
            continue
        before_stat = path.stat()
        with read_minute(path) as stream:
            lines = stream
            if compare_codecs:
                raw = stream.read()
                modeled.update(compare_encodings(raw, codecs))
                lines = io.BytesIO(raw)
            for line in lines:
                if line.startswith(
                    (
                        b'{"type":"market",',
                        b'{"type":"binance",',
                        b'{"type":"other_binance",',
                    )
                ):
                    continue
                row = json.loads(line)
                if row["type"] == "gap":
                    gaps[row.get("feed") or row.get("stream") or "unspecified"] += 1
        stat = path.stat()
        if (stat.st_size, stat.st_mtime_ns) != (
            before_stat.st_size,
            before_stat.st_mtime_ns,
        ):
            raise ValueError(f"minute changed while reading: {path.name}")
        codec = "gzip" if path.suffix == ".gz" else "zstd"
        file_counts[codec] += 1
        byte_counts[codec] += stat.st_size
        seen.add(minute)
        if session is not None:
            sessions.add(session)
        else:
            legacy += 1
        minute_seconds = minute * 60
        if (minute + 1) * MINUTE > now - FULL_RETENTION_DAYS * 24 * 60 * MINUTE:
            reason = "first_14_days"
        elif any(
            lo < minute_seconds + 60 and hi > minute_seconds for lo, hi in PROTECTED
        ):
            reason = "release_window"
        elif minute in kept_minutes:
            reason = "decision_window"
        else:
            reason = "requires_verification_before_removal"
        protected_files[reason] += 1
        protected_bytes[reason] += stat.st_size
        if minute in kept_minutes:
            retained_files[codec] += 1
            retained_bytes[codec] += stat.st_size

    expected = set(range(start // MINUTE, end // MINUTE))
    sealed_horizon = set(
        range(needed_from // MINUTE, min(needed_until, sealed_until) // MINUTE)
    )
    used = int(subprocess.check_output(["du", "-sk", data.parent]).split()[0]) * 1024
    free = shutil.disk_usage(data).free
    total = byte_counts.total()
    return {
        "raw_utc_half_open": [utc(start), utc(end)],
        "minutes_expected": len(expected),
        "minutes_present": len(seen),
        "missing_raw_minutes_utc": [utc(m * MINUTE) for m in sorted(expected - seen)],
        "compressed_files": file_counts.total(),
        "compressed_bytes": total,
        "gzip_files": file_counts["gzip"],
        "gzip_bytes": byte_counts["gzip"],
        "zstd_files": file_counts["zstd"],
        "zstd_bytes": byte_counts["zstd"],
        "identified_sessions": len(sessions),
        "files_without_session_id": legacy,
        "raw_gap_markers": sum(gaps.values()),
        "raw_gap_markers_by_stream": dict(gaps),
        "decision_horizon_needed_utc_half_open": [utc(needed_from), utc(needed_until)],
        "decision_horizon_declared_utc_half_open": [
            utc(decisions_from),
            utc(decisions_until),
        ],
        "decision_horizon_queried_utc_half_open": [utc(read_from), utc(read_until)]
        if read_from < read_until
        else [],
        "decision_horizon_time_complete": read_from == needed_from
        and read_until == needed_until,
        "decision_horizon_missing_raw_minutes": len(sealed_horizon - horizon_seen),
        "decision_horizon_unsealed_minutes": max(0, needed_until - sealed_until)
        // MINUTE,
        "retention_decision_scope": decision_scope,
        "minimum_full_retention_days": FULL_RETENTION_DAYS,
        "daily_alert_threshold_bytes": DAILY_REPORT_THRESHOLD,
        "policy_files_by_retention_reason": dict(protected_files),
        "policy_bytes_by_retention_reason": dict(protected_bytes),
        "full_day_paper_bytes_over_threshold": total > DAILY_REPORT_THRESHOLD
        if end - start == 24 * 60 * MINUTE and seen == expected
        else None,
        "decision_status_counts": dict(checks),
        "finalized_paper_decisions_touching_period": sum(checks.values()),
        "decisions_selecting_protected_minutes": len(times),
        "pending_paper_decisions_in_query": pending,
        "retained_compressed_files_for_observed_decisions": retained_files.total(),
        "retained_compressed_bytes_for_observed_decisions": retained_bytes.total(),
        "retained_gzip_files_for_observed_decisions": retained_files["gzip"],
        "retained_gzip_bytes_for_observed_decisions": retained_bytes["gzip"],
        "retained_fraction_of_present_bytes": retained_bytes.total() / total
        if total
        else None,
        "disk_measured_at_utc": utc(now),
        "latency_data_used_bytes": used,
        "latency_data_limit_bytes": DATA_LIMIT,
        "latency_data_headroom_bytes": DATA_LIMIT - used,
        "forward_recorder_stop_at_latency_data_bytes": RECORDER_STOP,
        "forward_recorder_headroom_bytes": RECORDER_STOP - used,
        "filesystem_free_bytes": free,
        "recorder_minimum_free_bytes": MIN_FREE,
        **(
            {
                "modeled_codec_bytes_for_period": dict(modeled),
                "lossless_files_verified_per_codec": file_counts.total(),
            }
            if compare_codecs
            else {}
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "start", type=utc_ms, help="first UTC archive minute (inclusive)"
    )
    parser.add_argument("end", type=utc_ms, help="UTC archive end (exclusive)")
    parser.add_argument(
        "--decisions-from",
        required=True,
        type=utc_ms,
        help="start of available decision history; full coverage requires start minus 15 minutes",
    )
    parser.add_argument(
        "--decisions-until",
        required=True,
        type=utc_ms,
        help="exclusive end of available decision history; full coverage requires end plus one minute",
    )
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument(
        "--compare-codecs",
        action="store_true",
        help="model gzip6, zstd9 and zstd12 per file in memory; requires pyarrow==20.0.0",
    )
    parser.add_argument(
        "--decision-scope",
        choices=("entries", "all"),
        default="entries",
        help="entries keeps filled, missed and below-minimum attempts; all reproduces the earlier measurement",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            measure(
                args.data,
                args.start,
                args.end,
                args.decisions_from,
                args.decisions_until,
                time.time_ns() // 1_000_000,
                compare_codecs=args.compare_codecs,
                decision_scope=args.decision_scope,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
