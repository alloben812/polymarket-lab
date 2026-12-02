"""Reconcile football hours 68–76 and the per-match bootstrap using sealed receipts."""

from hashlib import sha256
import json

from pmlab.stats import bootstrap_sum_ci
from ..report import (
    DATA,
    SOURCE,
    collect,
    deciding_orders,
    qualifying_orders,
    summarize,
)
from .hours_21_23 import audit, primary
from .hours_59_60 import hour_details
from .hours_61_67 import PREFIX67

PREFIX75 = "a000c1c5350092c046b22734053c7423c516c519920d95dcab7eee2fd4d4fbc4"
PREFIX76 = "1e63e2f5afbf5ac744b0aaf8c663cc85f3a9ddc3c490a50ebd938214e2609f49"


def checkpoint(hours, order):
    starts, rows, _ = collect(hours, order)
    missing = {cid for h in hours for cid in h["missing_outcomes"]}
    core = deciding_orders(qualifying_orders(rows, missing))
    summary = summarize(hours, order, frozen_scope=True)[0]
    decision = summary["decision"]
    bounds = {}
    for field in ("v_hold", "v_exit10"):
        by_match = dict.fromkeys(sorted(starts, key=lambda m: (starts[m], m)), 0.0)
        for row in core:
            if row["filled"]:
                if row[field] is None:
                    raise ValueError(f"Unvalued fill for {field}")
                by_match[row["match_id"]] += row[field]
        bounds[field] = bootstrap_sum_ci(
            list(by_match.values()), n_boot=2000, alpha=0.10, seed=7
        )
    if bounds["v_hold"] != (
        decision["bootstrap_p05_usd"],
        decision["bootstrap_p95_usd"],
    ):
        raise ValueError("Hold bootstrap disagrees with the protocol report")
    return {
        "out_of_sample": primary(hours, "")[0],
        "bootstrap_p05_p95_usd": bounds,
        "processed_matches": len(starts),
        "early_late_hold_usd": [decision["early_usd"], decision["late_usd"]],
        "verdict": decision["verdict"],
    }


def report():
    result = audit(previous=67, previous_sha=PREFIX67, through=76, through_sha=PREFIX76)
    root = DATA / "round1_fade"
    order = (SOURCE / "fresh_hours.txt").read_text().splitlines()
    hours = []
    digest = sha256()
    checkpoints = {}
    for count, key in enumerate(order[:76], 1):
        raw = (root / "hours" / (key + ".json")).read_bytes()
        digest.update(sha256(raw).digest())
        hours.append(json.loads(raw))
        if count >= 67:
            checkpoints[count] = checkpoint(hours, order)
            checkpoints[count]["prefix_sha256"] = digest.hexdigest()
    for count, expected in ((67, PREFIX67), (75, PREFIX75), (76, PREFIX76)):
        if checkpoints[count]["prefix_sha256"] != expected:
            raise ValueError(f"Changed sealed prefix at {count}")

    added = []
    for receipt in result["receipts"]:
        details = hour_details(receipt)
        provenance = hours[receipt["position"] - 1]["provenance"]
        path = root / "evidence" / provenance["range_receipt"]
        ranges = sorted(
            {tuple(json.loads(line)) for line in path.read_bytes().splitlines()}
        )
        ranges_hash = sha256(json.dumps(ranges).encode()).hexdigest()
        if (
            len(ranges) != provenance["verified_ranges"]
            or ranges_hash != provenance["range_manifest_sha256"]
        ):
            raise ValueError(f"Changed range receipt at {receipt['hour']}")
        added.append(
            {
                **receipt,
                **details,
                "verified_ranges": len(ranges),
                "range_manifest_sha256": ranges_hash,
            }
        )
    return {
        "checkpoints": checkpoints,
        "hours_68_to_76": added,
        "sample_comparison": result["primary"],
        "without_known_prior_reads": result["without_known_prior_reads"],
        "original_sample_hours_missing": result["original_sample_hours_missing"],
        "coverage": result["coverage"],
    }


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
