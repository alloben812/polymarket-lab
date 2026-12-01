"""Reproduce the first N days from sealed public recordings, including loss exhibits."""

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import tempfile

from latency.postgame.capture import read_segment
from latency.postgame.engine import Engine
from latency.postgame.service import ROOT, SECOND, empty_coverage, meter

DAY = 86400 * SECOND


def receipt(ns):
    return datetime.fromtimestamp(ns / SECOND, UTC).isoformat(timespec="milliseconds") if ns else None


def replay(files, db_path, *, days=7):
    if days < 1:
        raise ValueError("days must be positive")
    if db_path.exists():
        raise ValueError("offline replay requires a new database")
    coverage = empty_coverage()
    end = None
    cutoff_reached = False
    last_seen = None

    def before_cutoff(path):
        nonlocal end, cutoff_reached, last_seen
        for event in read_segment(path):
            ns = event["recv_ns"]
            if end is None and event["kind"] == "book":
                end = ns + days * DAY
            if end is not None and ns >= end:
                cutoff_reached = True
                continue  # exhaust the reader and verify its checksum
            last_seen = ns
            yield event

    with Engine(db_path) as engine:
        for path in sorted(files):
            engine.process_segment(path.name, meter(before_cutoff(path), coverage))
            coverage["segments"] += 1
            if cutoff_reached:
                break
        summary = engine.summary()
        cells = summary["cells"]
        first = coverage["first_book_ns"]
        wall_ns = ((end if cutoff_reached else last_seen) - first) if first else 0
        for c in cells.values():
            c["observed_net_usd_per_calendar_day"] = (
                float(c["settled_net_usd"]) * DAY / wall_ns if wall_ns else None
            )
        return dict(
            first_book_utc=receipt(first), observed_through_utc=receipt(last_seen),
            target_utc=receipt(end), elapsed_window_complete=cutoff_reached,
            calendar_days=wall_ns / DAY, confirmed_socket_hours=coverage["confirmed_ns"] / (3600 * SECOND),
            capture=coverage, markets=summary["markets"], signals=summary["signals"],
            alive_signals=summary["alive_signals"], left_open_signals=summary.get("left_open_signals"),
            cells=cells, losing_fill_evidence=engine.loss_exhibits(),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7, help="calendar days from the first observed book")
    parser.add_argument("--segments", type=Path, default=ROOT / "segments")
    parser.add_argument("--last-segment", help="inclusive sealed filename for an exact offline repeat")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    files = sorted(args.segments.glob("*.jsonl.zst"))
    if args.last_segment:
        if args.last_segment not in {p.name for p in files}:
            parser.error("requested sealed segment is missing")
        files = [p for p in files if p.name <= args.last_segment]
    with tempfile.TemporaryDirectory() as temp:
        doc = replay(files, Path(temp) / "report.sqlite", days=args.days)
    rendered = json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if args.output:
        path = args.output
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
            f.write(rendered)
        Path(f.name).replace(path)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
