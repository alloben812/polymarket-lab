"""Verify one published full UTC hour against the fixed cohort and its sealed inputs."""

import argparse
import csv
import hashlib
import io
import json
from datetime import UTC, datetime

from ..hourly_pool_share import (
    MODES, ROOT, ROSTER_RECEIPT_SHA, START, csv_data, digest_doc, empty_bins,
    iso, merge, method_key, minute_path, read_seal, render, sha,
)


def verify(start, root=ROOT):
    if start < START or start % 60:
        raise ValueError("choose a full UTC hour after the start of the series")
    folder = root / "hourly_pool_share"
    cohort = json.loads((folder / "cohort.json").read_bytes())
    if digest_doc(cohort) != ROSTER_RECEIPT_SHA:
        raise ValueError("fixed cohort changed")
    method = method_key(cohort["source_sha256"])
    with (folder / "hourly.csv").open(newline="") as source:
        saved = [row for row in csv.DictReader(source) if row["hour_utc"] == iso(start)]
    if len(saved) != len(MODES) or any(row["window_state"] != "full_hour" for row in saved):
        raise ValueError(f"full hour {iso(start)} has not been published")

    group = {mode: empty_bins() for mode in MODES}
    group.update(recorded=0, listed=0, all_books=0)
    digest = hashlib.sha256()
    late = {}
    missing = []
    previous_file = minute_path(root, start - 1)
    previous = sha(previous_file) if previous_file.exists() else None
    for tick in range(start, start + 60):
        source = minute_path(root, tick)
        note = read_seal(folder / "minutes" / method / f"{tick}.json", tick, method)
        if note is None and not source.exists():
            missing.append(iso(tick))
            previous = None
            continue
        if not source.exists() or note is None:
            raise ValueError(f"missing original file or minute receipt at {iso(tick)}")
        current = sha(source)
        if (current, previous) != (note["source_sha256"], note["predecessor_sha256"]):
            raise ValueError(f"source or predecessor hash differs at {iso(tick)}")
        digest.update(f"{tick} {current}\n".encode())
        previous = current
        group["recorded"] += 1
        group["listed"] += note["listing"]
        group["all_books"] += note["all_books"]
        for mode in MODES:
            merge(group[mode], note["bins"][mode])
        if not note["bins"]["by_30s"]["metrics"]["empty"][0]:
            late[iso(tick)] = note["bins"]["observed"]["metrics"]["empty"][0]

    rows = render({start: group}, cohort["cohort_count"], start, start + 60)
    if saved != list(csv.DictReader(io.StringIO(csv_data(rows)))):
        raise ValueError(f"published CSV differs from sealed minute receipts at {iso(start)}")
    return dict(
        rows=rows,
        minutes_without_source=missing,
        no_pairs_by_30s=late,
        source_manifest_sha256=digest.hexdigest(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hour", help="UTC hour, for example 2026-12-02T15:00Z")
    args = parser.parse_args()
    hour = datetime.strptime(args.hour, "%Y-%m-%dT%H:00Z")
    print(json.dumps(verify(int(hour.replace(tzinfo=UTC).timestamp() // 60)), indent=2))
