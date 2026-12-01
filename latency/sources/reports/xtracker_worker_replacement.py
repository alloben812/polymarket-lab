"""Verify the two sealed 4.4 segments on either side of the December 1 XTracker deployment."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from .london_11c_check import records
from .recorder_recovery_check import ROOT, chunk, fingerprint

REPORT = Path(__file__).with_name("2026-12-01-xtracker-worker-replacement.json")
RESUMED = 1796138468199
WITNESS_FILE_SHA = "deaadc5558141c01141a493ccbea0ea9c390c18db1a94a3bdba07f165528f6e8"
WITNESS_CANONICAL_SHA = (
    "e1d5db698dc72822f17c8e3afebf11c475c88a8ea90d5df9dadf0bed4cdbb976"
)


def segment(stamp):
    summary, _ = chunk(stamp)
    folder = ROOT / str(stamp)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    pairs = {
        m["condition_id"]: {"slug": m["slug"], "tokens": m["tokens"]}
        for m in manifest["markets"]
    }
    if any(len(p["tokens"]) != 2 for p in pairs.values()):
        raise ValueError("A registered market lacks two outcome tokens")
    periods = {}
    gaps = []
    for row in records(folder / "xtracker.jsonl.gz"):
        if row["t"] in ("gap", "refused"):
            gaps.append(row)
        if row["t"] == "source_poll":
            observation = [row["ms"], row["total"]]
            series = periods.setdefault(row["event"], dict(polls=0, first=observation))
            series["polls"] += 1
            series["last"] = observation
            if row.get("baseline_after_gap"):
                series.setdefault("recovery_baselines_ms", []).append(row["ms"])
    face = summary["book"]
    return dict(
        start_ms=stamp,
        done_ms=summary["done_ms"],
        markets=summary["markets"],
        tokens=summary["tokens"],
        sha256=summary["sha256"],
        errors=summary["errors"],
        first_market_ms=face["first_received_ms"],
        last_market_ms=face["last_received_ms"],
        first_frame_snapshot_tokens=face["first_frame_snapshot_tokens"],
        tokens_with_snapshot=face["tokens_with_snapshot"],
        market_events=face["kinds"],
        first_print_ms=face["first_print_ms"],
        market_gaps=face["gap_markers"],
        market_interruptions=face["interruptions_between_market_frames"],
        xtracker=dict(
            counts=summary["sources"]["xtracker"]["rows"], periods=periods, gaps=gaps
        ),
        other_sources={k: v for k, v in summary["sources"].items() if k != "xtracker"},
    ), pairs


def proof(witness):
    canonical = json.dumps(witness, sort_keys=True, separators=(",", ":")).encode()
    if sha256(canonical).hexdigest() != WITNESS_CANONICAL_SHA:
        raise ValueError("Intervention witness differs")
    source = subprocess.check_output(
        ["git", "show", witness["committed_source"] + ":latency/sources/extra.py"],
        cwd=Path(__file__).resolve().parents[3],
    )
    if sha256(source).hexdigest() != witness["source_sha256"]:
        raise ValueError("Worker source differs")
    old = witness["latest_done_segment"]
    consecutive = sorted(
        int(p.name)
        for p in ROOT.iterdir()
        if p.is_dir() and p.name.isdecimal() and old <= int(p.name) <= RESUMED
    )
    if consecutive != [old, RESUMED]:
        raise ValueError("The specified custody intervals are not successive")
    new = RESUMED
    before, old_pairs = segment(old)
    after, new_pairs = segment(new)
    if (
        before["sha256"]["done"] != witness["prior_done_sha256"]
        or before["done_ms"] != witness["prior_done_ms"]
        or not before["last_market_ms"]
        <= before["done_ms"]
        <= witness["stopped_ms"]
        <= witness["kickstart_ms"]
        <= witness["checked_new_pid_ms"]
        <= new
        <= after["first_market_ms"]
        or witness["previous_pid"] == witness["current_pid"]
        or not witness["watcher_frozen_no_gzip"]
        or not witness["watcher_frozen_no_established_tcp"]
        or witness["kickstart_ms"] - witness["stopped_ms"] < 3250
    ):
        raise ValueError("Replacement boundary differs")
    retained = old_pairs.keys() & new_pairs.keys()
    old_periods = before["xtracker"]["periods"]
    new_periods = after["xtracker"]["periods"]
    return dict(
        intervention=witness,
        intervention_file_sha256=WITNESS_FILE_SHA,
        previous=before,
        resumed=after,
        retained_condition_ids=len(retained),
        retained_identical_side_pairs=sum(
            old_pairs[k]["tokens"] == new_pairs[k]["tokens"] for k in retained
        ),
        added_conditions={
            k: new_pairs[k]["slug"] for k in new_pairs.keys() - old_pairs.keys()
        },
        removed_conditions={
            k: old_pairs[k]["slug"] for k in old_pairs.keys() - new_pairs.keys()
        },
        market_interreceipt_ms=after["first_market_ms"] - before["last_market_ms"],
        replacement_to_first_market_ms=after["first_market_ms"]
        - witness["kickstart_ms"],
        xtracker_interreceipt_ms={
            k: new_periods[k]["first"][0] - old_periods[k]["last"][0]
            for k in old_periods.keys() & new_periods.keys()
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--witness", type=Path)
    args = parser.parse_args()
    if args.witness and fingerprint(args.witness) != WITNESS_FILE_SHA:
        raise ValueError("Original intervention file differs")
    witness = (
        json.loads(args.witness.read_bytes())
        if args.witness
        else json.loads(REPORT.read_bytes())["intervention"]
    )
    print(json.dumps(proof(witness), indent=2, sort_keys=True))
