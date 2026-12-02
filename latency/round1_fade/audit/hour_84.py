"""Check hour 84 against its sealed receipt, entry books and prior-read control."""

import csv
from hashlib import sha256
import json

from ..report import DATA, SOURCE, ruling_diagnostics
from .hours_21_23 import audit
from .hours_59_60 import hour_details
from .hours_68_76 import checkpoint

PREFIX83 = "25d0a9c0e5bb000420abe083ff1dbe2f865bafcaf70c43d1a5464515aac1f506"
PREFIX84 = "7da3278581d3103e5eecae98c0228a3e6c4b5619baf343536b009d050ed69e6e"
HOUR_SHA = "7b54dced3faefbdb0bc0930667258cc7588623b65619e40074f1eced117a95aa"


def report(through=84, previous_sha=PREFIX83, through_sha=PREFIX84, hour_sha=HOUR_SHA):
    previous = through - 1
    result = audit(previous=previous, previous_sha=previous_sha, through=through, through_sha=through_sha)
    (receipt,) = result["receipts"]
    if receipt["sha256"] != hour_sha:
        raise ValueError(f"Hour {through} receipt changed")
    detail = hour_details(receipt)
    order = (SOURCE / "fresh_hours.txt").read_text().splitlines()
    root = DATA / "round1_fade"
    hours = [
        json.loads((root / "hours" / f"{h}.json").read_bytes()) for h in order[:through]
    ]
    current = hours[-1]
    evidence = current["provenance"]
    lines = (root / "evidence" / evidence["range_receipt"]).read_bytes().splitlines()
    ranges = sorted({tuple(json.loads(line)) for line in lines})
    manifest = sha256(json.dumps(ranges).encode()).hexdigest()
    if (
        len(ranges) != evidence["verified_ranges"]
        or manifest != evidence["range_manifest_sha256"]
    ):
        raise ValueError("Range manifest changed")

    with (SOURCE / "audit/prior-sports-reads.csv").open(newline="") as source:
        (previous_read,) = [
            row for row in csv.DictReader(source) if row["candidate_utc"] == receipt["hour"]
        ]
    if current["fresh_global"] is not False or previous_read["frozen_rank"] != str(through):
        raise ValueError("Prior-read classification changed")
    before, _ = ruling_diagnostics(hours[:-1], order)
    unchanged = dict(
        before, excluded_processed_hours=before["excluded_processed_hours"] + 1
    )
    if unchanged != result["without_known_prior_reads"]:
        raise ValueError("An excluded hour changed the prior-read control")
    return {
        "prefix_sha256": through_sha,
        "receipt": {**receipt, **detail},
        "verified_ranges": len(ranges),
        "range_manifest_sha256": manifest,
        "previous_read": previous_read,
        "without_known_prior_reads": result["without_known_prior_reads"],
        "out_of_sample": {n: checkpoint(hours[:n], order) for n in (previous, through)},
        "original_sample": result["primary"]["original_sample"],
    }


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
