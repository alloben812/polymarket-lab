"""Observe allocated bytes under latency/data, including each hard-linked file once."""

import argparse
from datetime import UTC, datetime
import json
import os
import shutil
import sqlite3
import subprocess
import time

from latency.disk_policy import DAILY_REPORT_THRESHOLD, DATA_LIMIT
from latency.run import DATA

DAY = 86_400_000_000_000
TOLERANCE = DAY // 48  # One missed 15-minute poll still permits a daily comparison.


def iso(ns):
    return datetime.fromtimestamp(ns / 1e9, UTC).isoformat(timespec="milliseconds")


def allocated_bytes(root):
    # Same allocated-block convention used by the research recorders on macOS.
    env = dict(os.environ, LC_ALL="C")
    for attempt in range(3):
        result = subprocess.run(
            ["du", "-sk", str(root)], env=env, capture_output=True, text=True
        )
        if result.returncode == 0:
            return int(result.stdout.split()[0]) * 1024
        if attempt == 2 or "No such file or directory" not in result.stderr:
            raise RuntimeError("unable to measure the complete research data directory")
    raise AssertionError("unreachable")


def database(root):
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "disk-observations.sqlite", timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS observations (
        ns INTEGER PRIMARY KEY, allocated INTEGER NOT NULL, free INTEGER NOT NULL,
        elapsed_ms INTEGER NOT NULL)""")
    return db


def assessment(db, row):
    ns, allocated, free = row["ns"], row["allocated"], row["free"]
    baseline = db.execute(
        "SELECT ns,allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns DESC LIMIT 1",
        (ns - DAY - TOLERANCE, ns - DAY),
    ).fetchone()
    result = dict(
        observed_utc=iso(ns),
        allocated_bytes=allocated,
        quota_bytes=DATA_LIMIT,
        quota_headroom_bytes=DATA_LIMIT - allocated,
        filesystem_free_bytes=free,
        scan_elapsed_ms=row["elapsed_ms"],
        daily_threshold_bytes=DAILY_REPORT_THRESHOLD,
        daily_comparison=None,
        above_daily_threshold=None,
    )
    if baseline is None:
        earliest = db.execute(
            "SELECT min(ns) FROM observations WHERE ns<=?", (ns,)
        ).fetchone()[0]
        span = ns - earliest
        result["state"] = (
            "less_than_24h" if span < DAY else "missing_comparable_observation"
        )
        result["observed_span_seconds"] = round(span / 1e9, 3)
        return result
    elapsed = ns - baseline["ns"]
    growth = allocated - baseline["allocated"]
    result.update(
        state="measured",
        above_daily_threshold=growth * DAY > DAILY_REPORT_THRESHOLD * elapsed,
        daily_comparison=dict(
            from_utc=iso(baseline["ns"]),
            from_allocated_bytes=baseline["allocated"],
            elapsed_seconds=round(elapsed / 1e9, 3),
            net_change_bytes=growth,
            net_change_bytes_per_24h=round(growth * DAY / elapsed),
        ),
    )
    return result


def observe(root=DATA):
    db = database(root)
    try:
        with db:
            # Serialize overlapping samplers; all other recorders continue writing.
            db.execute("BEGIN IMMEDIATE")
            tick = time.monotonic_ns()
            allocated = allocated_bytes(root)
            free = shutil.disk_usage(root).free
            ns = time.time_ns()
            elapsed = (time.monotonic_ns() - tick) // 1_000_000
            latest_ns = db.execute("SELECT max(ns) FROM observations").fetchone()[0]
            if latest_ns is not None and ns <= latest_ns:
                raise ValueError(
                    "wall clock has not advanced beyond the last observation"
                )
            db.execute(
                "INSERT INTO observations VALUES (?,?,?,?)",
                (ns, allocated, free, elapsed),
            )
            row = db.execute("SELECT * FROM observations WHERE ns=?", (ns,)).fetchone()
            result = assessment(db, row)
            result["new_threshold_exceedance"] = result["above_daily_threshold"] is True
            if result["new_threshold_exceedance"]:
                previous_rows = db.execute(
                    "SELECT * FROM observations WHERE ns < ? ORDER BY ns DESC", (ns,)
                )
                for previous in previous_rows:
                    above = assessment(db, previous)["above_daily_threshold"]
                    if above is not None:
                        result["new_threshold_exceedance"] = not above
                        break
            return result
    finally:
        db.close()


def history(days, root=DATA):
    """Latest actual observation in each of the last N sampled UTC dates."""
    path = root / "disk-observations.sqlite"
    if not path.exists():
        return []
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        rows = db.execute(
            """SELECT * FROM observations WHERE ns IN (
            SELECT max(ns) FROM observations GROUP BY ns / ? ORDER BY max(ns) DESC LIMIT ?
        ) ORDER BY ns DESC""",
            (DAY, days),
        ).fetchall()
        return [assessment(db, row) for row in rows]
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("observe", "history"), nargs="?", default="observe"
    )
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()
    if args.days < 1:
        parser.error("--days must be positive")
    value = observe() if args.command == "observe" else history(args.days)
    print(json.dumps(value, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
