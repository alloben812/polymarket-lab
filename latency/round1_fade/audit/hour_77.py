"""Reconcile the four primary football entries and the prior-read control at hour 77."""

import csv
from hashlib import sha256
import json

from ..report import DATA, SOURCE, ruling_diagnostics
from .hours_21_23 import audit
from .hours_59_60 import hour_details
from .hours_68_76 import PREFIX76, checkpoint

PREFIX77 = "d81923a70fe5181dc8ba126a1b207a6550b98fd4a4d2a2c970f06ee79e0d8e69"
HOUR_SHA = "0827e755217504c5b49396fe6a44c1ef8e6a1828f27e6297fea7c7f6e83a8a25"


def report():
    result = audit(previous=76, previous_sha=PREFIX76, through=77, through_sha=PREFIX77)
    (receipt,) = result["receipts"]
    if receipt["sha256"] != HOUR_SHA:
        raise ValueError("Hour 77 changed")
    detail = hour_details(receipt)
    order = (SOURCE / "fresh_hours.txt").read_text().splitlines()
    root = DATA / "round1_fade"
    hours = [
        json.loads((root / "hours" / (hour + ".json")).read_bytes())
        for hour in order[:77]
    ]
    current = hours[-1]
    evidence = current["provenance"]
    lines = (root / "evidence" / evidence["range_receipt"]).read_bytes().splitlines()
    ranges = sorted({tuple(json.loads(line)) for line in lines})
    if (
        len(ranges) != evidence["verified_ranges"]
        or sha256(json.dumps(ranges).encode()).hexdigest()
        != evidence["range_manifest_sha256"]
    ):
        raise ValueError("Range manifest changed")

    signal_ids = {event["market_id"] for event in current["events"]}
    filled_ids = [fill["market_id"] for fill in detail["fills"]]
    if set(filled_ids) != signal_ids or len(filled_ids) != len(signal_ids):
        raise ValueError("Expected one primary fill on every signal market")
    with (SOURCE / "audit/prior-sports-reads.csv").open(newline="") as source:
        (prior_read,) = [
            row
            for row in csv.DictReader(source)
            if row["candidate_utc"] == receipt["hour"]
        ]
    if current["fresh_global"] is not False or prior_read["frozen_rank"] != "77":
        raise ValueError("Prior-read classification changed")
    before, _ = ruling_diagnostics(hours[:-1], order)
    after = result["without_known_prior_reads"]
    for key in before:
        expected = before[key] + 1 if key == "excluded_processed_hours" else before[key]
        if after[key] != expected:
            raise ValueError(f"Prior-read sensitivity changed in {key}")
    return {
        "prefix_sha256": PREFIX77,
        "receipt": {**receipt, **detail},
        "verified_ranges": len(ranges),
        "range_manifest_sha256": evidence["range_manifest_sha256"],
        "previous_read": prior_read,
        "without_known_prior_reads": after,
        "out_of_sample_through_77": checkpoint(hours, order),
        "original_sample": result["primary"]["original_sample"],
    }


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
