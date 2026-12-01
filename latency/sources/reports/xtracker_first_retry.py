"""Verify the first successful XTracker retry inside one sealed public segment."""

from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import subprocess

from .recorder_recovery_check import ROOT, fingerprint
from .xtracker_worker_replacement import RESUMED

CURRENT = 1796142911600
PREVIOUS_TIMEOUT = 1796141003275
CODE = "49f8354952152a2c1bb8578768b832fcecfefb5a"
SOURCE_SHA = "a007b67e5eb1d70782ba74a43dfec5156cc1a7a8f92a5b6906058a8158401789"


def audit():
    source = subprocess.check_output(
        ["git", "show", CODE + ":latency/sources/extra.py"],
        cwd=Path(__file__).resolve().parents[3],
    )
    if sha256(source).hexdigest() != SOURCE_SHA:
        raise ValueError("Worker revision differs")
    stamps = sorted(
        int(p.name)
        for p in ROOT.iterdir()
        if p.name.isdecimal() and RESUMED <= int(p.name) <= CURRENT
    )
    inputs = {}
    earlier = []
    for stamp in stamps:
        folder = ROOT / str(stamp)
        seal = json.loads((ROOT / "reduced" / f"{stamp}.json").read_bytes())
        raw = (folder / "xtracker.jsonl.gz").read_bytes()
        digest = sha256(raw).hexdigest()
        if digest != seal["files"]["xtracker.jsonl.gz"]:
            raise ValueError("Sealed stream differs")
        inputs[stamp] = digest
        rows = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
        gaps = [i for i, r in enumerate(rows) if r["t"] == "gap"]
        if stamp != CURRENT:
            if any(r.get("baseline_after_gap") for r in rows) or any(
                i != len(rows) - 1 for i in gaps
            ):
                raise ValueError("An earlier mid-segment recovery exists")
            earlier.extend((stamp, rows[i]["ms"]) for i in gaps)
    if earlier != [(PREVIOUS_TIMEOUT, 1796141604892)] or stamps[-1] != CURRENT:
        raise ValueError("Earlier timeout history differs")
    (index,) = gaps
    marker = rows[index]
    if (
        marker.get("network_timeout") is not True
        or marker.get("recovery") != "single_retry_if_time"
    ):
        raise ValueError("No bounded retry handler marker")
    before, after = rows[:index], rows[index + 1 :]
    if any(r["t"] != "source_poll" for r in before + after) or any(
        r.get("baseline_after_gap") for r in before
    ):
        raise ValueError("Unclassified XTracker records")
    periods = {}
    for key in sorted({r["event"] for r in before + after}):
        previous = [r for r in before if r["event"] == key]
        subsequent = [r for r in after if r["event"] == key]
        if [r for r in subsequent if r.get("baseline_after_gap")] != subsequent[
            :1
        ] or not subsequent:
            raise ValueError(
                "Expected a baseline on exactly the first resumed observation of each period"
            )
        periods[key] = dict(
            prior_polls=len(previous),
            post_gap_polls=len(subsequent),
            last_before=previous[-1],
            first_after=subsequent[0],
            last_after=subsequent[-1],
            interreceipt_ms=subsequent[0]["ms"] - previous[-1]["ms"],
        )
    done = json.loads((folder / "done.json").read_bytes())
    if (
        done["end"] != seal["end"]
        or done["errors"]
        or not all(r["ms"] < done["end"] for r in after)
    ):
        raise ValueError("Recovery does not precede successful segment closure")
    return dict(
        segment=CURRENT,
        source_commit=CODE,
        source_sha256=SOURCE_SHA,
        stream_sha256=inputs,
        previous_timeout_markers=earlier,
        gap=marker,
        first_resumed_response=after[0],
        marker_to_first_response_ms=after[0]["ms"] - marker["ms"],
        marker_to_seal_ms=done["end"] - marker["ms"],
        inferred_dispatch_window_ms=[marker["ms"] + 3000, after[0]["ms"]],
        pre_gap_polls=len(before),
        post_gap_polls=len(after),
        source_counts=Counter(r["t"] for r in rows),
        periods=periods,
        done=done,
        done_sha256=fingerprint(folder / "done.json"),
        reduced_facts=len(seal["facts"]),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
