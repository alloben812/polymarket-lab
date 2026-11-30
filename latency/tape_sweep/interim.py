"""Run the frozen estimator on the first complete cross-family rank prefix."""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import UTC, datetime
import fcntl
import hashlib
import json
import os
import sqlite3
import time

from . import fetch, finalize

STAGE = fetch.DATA / "interim"


def utc():
    return datetime.now(UTC).isoformat(timespec="seconds")


def select_prefix(sample, completed):
    """Scan every rank against the frozen sample, including families with gaps."""
    selected = []
    for rank in range(1, max(m["rank"] for m in sample) + 1):
        group = [m for m in sample if m["rank"] == rank]
        if any(m["cid"] not in completed for m in group):
            break
        selected.extend(group)
    return selected


def readonly():
    path = (fetch.DATA / "state.sqlite").resolve()
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=20)
    db.row_factory = sqlite3.Row
    return db


def calculate(stage):
    if (stage / "calculated.json").exists():
        return
    paths = finalize.original_inputs()
    if not paths:
        raise ValueError("Missing frozen sample and universe")
    universe = finalize.loadfile(paths[1])
    sample = finalize.checked_metadata(
        fetch.sample(), finalize.loadfile(paths[0]), universe
    )
    out = stage / "out"
    out.mkdir(exist_ok=True)
    for script in finalize.SCRIPTS:
        (stage / script).write_bytes(fetch.blob(script))
    with closing(readonly()) as db:
        plan = stage / "selection.json"
        if not plan.exists():
            closed = dict(
                db.execute("SELECT cid,n FROM markets WHERE done=1 AND cursor IS NULL")
            )
            selected = select_prefix(sample, closed)
            if not selected:
                raise ValueError("No rank complete in all families")
            meta = dict(
                r_eff=selected[-1]["rank"],
                markets=len(selected),
                rows_seen=sum(closed[m["cid"]] for m in selected),
                rows_retained=sum(
                    min(fetch.RETAIN, closed[m["cid"]]) for m in selected
                ),
                started_utc=utc(),
                estimator_commit=fetch.PIN,
                cids_sha256=hashlib.sha256(
                    "\n".join(m["cid"] for m in selected).encode()
                ).hexdigest(),
            )
            fetch.atomic_json(plan, meta)
        meta = finalize.loadfile(plan)
        selected = [m for m in sample if m["rank"] <= meta["r_eff"]]
        if (
            hashlib.sha256("\n".join(m["cid"] for m in selected).encode()).hexdigest()
            != meta["cids_sha256"]
        ):
            raise ValueError("Frozen rank selection changed")
        tapes = stage / "tapes"
        sample_path = stage / "full-sample.json"
        # s4 derives the real rank limit from absent ranks in this full universe.
        fetch.atomic_json(sample_path, sample)
        fetch.atomic_json(out / "universe.json", universe)
        events = stage / "events.jsonl.gz"
        if not events.exists():
            if finalize.disk_used() + 2_000_000_000 >= fetch.DISK_BUDGET:
                raise ValueError("Insufficient space for temporary calculation")
            if not (tapes / "status.jsonl").exists():
                finalize.export_tapes(db, selected, tapes)
            finalize.frozen_call(
                stage / finalize.SCRIPTS[0], (sample_path, tapes, events), stage
            )
    for m in selected:
        (tapes / (m["cid"] + ".jsonl.gz")).unlink(missing_ok=True)
    finalize.frozen_call(
        stage / finalize.SCRIPTS[1], (sample_path, tapes, events, out), stage
    )
    finalize.frozen_call(stage / finalize.SCRIPTS[2], (out,), stage)
    result = finalize.loadfile(out / "summary.json")
    if (
        result["r_eff"],
        result["markets_used"],
        result["rows"],
        result["families"],
        result["markets_failed"],
    ) != (meta["r_eff"], meta["markets"], meta["rows_retained"], 82, 0):
        raise ValueError("Frozen estimator output disagrees with selected cohort")
    ended = utc()
    meta.update(
        calculated_utc=ended,
        elapsed_minutes=round(
            (
                datetime.fromisoformat(ended)
                - datetime.fromisoformat(meta["started_utc"])
            ).total_seconds()
            / 60,
            3,
        ),
    )
    fetch.atomic_json(stage / "calculated.json", meta)
    print(json.dumps(meta), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("calculate", "publish"))
    args = parser.parse_args()
    os.umask(0o077)
    os.nice(15)
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[key] = "1"
    STAGE.mkdir(parents=True, exist_ok=True)
    with (STAGE / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fetch.sleep_to(fetch.exclusion_until(time.time(), safety=15))
        if args.action == "calculate":
            calculate(STAGE)
        else:
            from .interim_report import publish

            meta = finalize.loadfile(STAGE / "calculated.json")
            sample = [
                m
                for m in finalize.loadfile(STAGE / "full-sample.json")
                if m["rank"] <= meta["r_eff"]
            ]
            publish(STAGE, sample, finalize.loadfile(STAGE / "out/universe.json"), meta)


if __name__ == "__main__":
    main()
