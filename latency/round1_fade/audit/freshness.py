"""Audit previously read sports partitions from the frozen Git tree, without using event values."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta
from hashlib import sha1, sha256
from pathlib import Path
import re
import subprocess
import sys

REVISION = "8edb6dbed249fd6911a61a8ad0fb43145cf14e7d"
HOURS_PATH = "studies/gaps/round1/r02_soccer_fade_hold/fresh_hours.txt"
HOURS_DIGEST = "b97968b7ee7f783eef57edeaea0e9e199ac8d64f4198aa9c17b32260f113993e"
AUDIT_PATH = "studies/gaps/soccer_follow_books/audit"
OUT_FILE = Path(__file__).with_name("prior-sports-reads.csv")
COLUMNS = ("frozen_rank", "candidate_utc", "past_audited_hour", "read_as")
HOUR = r"\d{4}-\d\d-\d\dT\d\d"


def git(*args):
    return subprocess.check_output(["git", *args])


def generate():
    raw = git("show", f"{REVISION}:{HOURS_PATH}")
    if sha256(raw).hexdigest() != HOURS_DIGEST:
        raise ValueError("unexpected frozen hour list")
    hours = raw.decode().splitlines()
    if len(set(hours)) != len(hours) or hours != sorted(
        hours, key=lambda h: sha1(h.encode()).digest()
    ):
        raise ValueError("frozen hour order or uniqueness changed")
    paths = (
        git("ls-tree", "--name-only", f"{REVISION}:{AUDIT_PATH}").decode().splitlines()
    )
    # Direct children only: the audit's superseded preliminary v1/ isn't evidence of extra hours.
    central = sorted(
        m[1] for path in paths if (m := re.fullmatch(rf"ev_({HOUR})\.csv", path))
    )
    adjacent = defaultdict(list)
    for tag in central:
        center = datetime.fromisoformat(tag)
        for offset, role in (
            (-1, "previous_sports_prints"),
            (1, "next_sports_book_and_exit"),
        ):
            neighbor = (center + timedelta(hours=offset)).isoformat(timespec="hours")
            adjacent[neighbor].append((tag, role))
    if set(hours) & set(central):
        raise ValueError("a previous central hour appears on the frozen list")
    rows = [
        (rank, h, original, role)
        for rank, h in enumerate(hours, 1)
        for original, role in adjacent.get(h, ())
    ]
    return rows, (len(hours), len(central), len(adjacent), len({r[1] for r in rows}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--csv", action="store_true", help="print evidence pairs to stdout"
    )
    args = parser.parse_args()
    rows, (hours, central, neighbors, common) = generate()
    if args.csv:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(rows)
    else:
        with OUT_FILE.open(newline="") as f:
            stored = list(csv.reader(f))
        if stored != [list(COLUMNS)] + [[str(v) for v in row] for row in rows]:
            raise ValueError(
                "checked-in evidence table differs from independent Git calculation"
            )
        print(
            f"frozen={hours} old_audit_centers={central} center_overlap=0 "
            f"distinct_old_sports_neighbors={neighbors} confirmed_frozen_overlap={common} "
            f"evidence_pairs={len(rows)} manifest=OK"
        )


if __name__ == "__main__":
    main()
