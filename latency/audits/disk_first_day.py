"""Reproduce the first full-day storage comparison and two retained file groups."""

import json
import sqlite3
from contextlib import closing

from latency.disk_usage import DAY, assessment, iso
from latency.run import DATA

END_NS = 1796150205045809000
SESSION = (
    "c4-legacy/runs/c9fc535483462d9707a462d4dba4936e658bf9d5d80aec1247e8d0861b3b9e27/"
    "20261130T194911Z-383d25"
)


def retained(paths, start_ns, end_ns):
    count = blocks = 0
    for path in paths:
        stat = path.stat()
        if (
            path.is_symlink()
            or stat.st_nlink != 1
            or stat.st_birthtime <= start_ns / 1e9
            or max(stat.st_ctime_ns, stat.st_mtime_ns) > end_ns
        ):
            raise ValueError(f"File outside the measured interval: {path.name}")
        count += 1
        blocks += stat.st_blocks
    return {"files": count, "allocated_bytes": blocks * 512}


def report(root=DATA):
    database = (root / "disk-observations.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database, uri=True)) as db:
        db.row_factory = sqlite3.Row
        end = db.execute("SELECT * FROM observations WHERE ns=?", (END_NS,)).fetchone()
        if end is None:
            raise ValueError("Missing the first complete-day observation")
        first = db.execute("SELECT min(ns) FROM observations").fetchone()[0]
        previous = db.execute(
            "SELECT max(ns) FROM observations WHERE ns < ?", (END_NS,)
        ).fetchone()[0]
        daily = assessment(db, end)
        baseline = daily["daily_comparison"]
        if (
            previous is None
            or previous - first >= DAY
            or baseline is None
            or baseline["from_utc"] != iso(first)
        ):
            raise ValueError("Unexpected first full-day comparison")
    campaign = json.loads((root / "rewards/campaign.json").read_bytes())
    first_minute = campaign["start_minute"]
    last_minute = END_NS // 60_000_000_000 - 1
    minutes = (
        root / "rewards/minutes" / f"{minute}.jsonl.zst"
        for minute in range(first_minute, last_minute + 1)
    )
    reward_files = retained((path for path in minutes if path.is_file()), first, END_NS)
    legacy_dir = root / SESSION
    if not legacy_dir.is_dir():
        raise ValueError("Missing the completed 5.2 session")
    legacy_files = retained(
        (p for p in legacy_dir.rglob("*") if p.is_file()), first, END_NS
    )
    return {
        "total": daily,
        "baseline_ns": first,
        "end_ns": END_NS,
        "retained_C12_sealed_minutes": {
            "first_minute": first_minute,
            "last_elapsed_minute": last_minute,
            **reward_files,
        },
        "retained_5_2_completed_session": {"path": SESSION, **legacy_files},
    }


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
