"""Reproduce the first N days from sealed public recordings, including loss exhibits."""

import argparse
from copy import deepcopy
from datetime import UTC, datetime
import json
from pathlib import Path
import tempfile

from latency.postgame.capture import read_segment
from latency.postgame.engine import Engine
from latency.postgame.service import ROOT, SECOND, credit_frame, empty_coverage

DAY = 86400 * SECOND


def receipt(ns):
    return datetime.fromtimestamp(ns / SECOND, UTC).isoformat(timespec="milliseconds") if ns else None


def account_snapshot(engine, wall_ns, window_complete):
    summary = engine.summary()
    cells = summary["cells"]
    for c in cells.values():
        c["observed_net_usd_per_calendar_day"] = (
            float(c["settled_net_usd"]) * DAY / wall_ns if wall_ns else None
        )
        c["fills_awaiting_outcome"] = c["filled_orders"] - c["settled_filled"]
        c["result_final"] = bool(
            window_complete and not c["open_orders"] and not c["fills_awaiting_outcome"]
            and not c["uncertain"] and not c.get("ambiguous_prints")
            and not c.get("outcome_conflicts") and c.get("settled_amounts_exact", True)
        )
    return dict(
        markets=summary["markets"], signals=summary["signals"],
        alive_signals=summary["alive_signals"], left_open_signals=summary.get("left_open_signals"),
        cells=cells, losing_fill_evidence=deepcopy(engine.loss_exhibits()),
    )


def replay(files, db_path, *, days=7):
    if days < 1:
        raise ValueError("days must be positive")
    if db_path.exists():
        raise ValueError("offline replay requires a new database")
    coverage = empty_coverage()
    end = last_seen = followup_seen = cutoff_summary = None

    def measured(path, engine):
        nonlocal end, last_seen, followup_seen, cutoff_summary
        # Preserve file ordinals and process settlements received after the anniversary.
        for event in read_segment(path):
            ns = event["recv_ns"]
            if end is None and event["kind"] == "book":
                end = ns + days * DAY
                engine.set_admission_deadline(end)
            if end is not None and ns >= end:
                if cutoff_summary is None:
                    engine.advance_before_receipt(event, end)
                    cutoff_summary = account_snapshot(engine, days * DAY, True)
                followup_seen = ns
            else:
                last_seen = ns
                credit_frame(coverage, event)
            yield event

    with Engine(db_path) as engine:
        for path in sorted(files):
            if cutoff_summary is None:
                coverage["segments"] += 1
            engine.process_segment(path.name, measured(path, engine))
        first = coverage["first_book_ns"]
        complete = cutoff_summary is not None
        wall_ns = ((end if complete else last_seen) - first) if first else 0
        latest = account_snapshot(engine, wall_ns, complete)
        as_observed = cutoff_summary if complete else latest
        return dict(
            first_book_utc=receipt(first), observed_through_utc=receipt(last_seen),
            target_utc=receipt(end), elapsed_window_complete=complete,
            calendar_days=wall_ns / DAY,
            confirmed_socket_hours=coverage["confirmed_ns"] / (3600 * SECOND),
            capture=coverage, **as_observed,
            cohort_followup=dict(through_utc=receipt(followup_seen), **latest) if complete else None,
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
