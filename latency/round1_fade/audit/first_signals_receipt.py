"""Verify or atomically install the first soccer signal-hour correction using the frozen receipt."""

import argparse
from collections import Counter
import fcntl
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..source import ROOT


HOUR = "2026-10-21T20"
ORIGINAL = "fc264e1787d170cba41cb2afb27edfa77c2d7a29bfd6b37935645f20cf01ae82"
RECEIPT = Path(__file__).with_name("first-signals-20261021T20.json.gz")
SIGNAL = (
    "match_id",
    "market_id",
    "t0_ms",
    "delay_s",
    "stake_usd",
    "side",
    "winner",
    "level",
    "extreme",
    "confirmation_ms",
    "alive",
    "entry_attempted",
    "resolved",
)
KEY = ("market_id", "t0_ms", "delay_s", "stake_usd")


def sha(raw):
    return sha256(raw).hexdigest()


def revised(original, receipt, fingerprint):
    """Rebuild only the two execution grids, preserving their original ordering."""
    if (
        receipt["hour"] != original["hour"]
        or receipt["provenance"] != original["provenance"]
        or receipt["catalog_sha256"] != original["catalog_sha256"]
    ):
        raise ValueError("receipt does not describe original inputs")
    updated = dict(original)
    for name, sample in (("events", "OOS"), ("in_sample_events", "IS")):
        orders = [
            row
            for market in receipt["audited_markets"]
            if {d["sample"] for d in market["decisions"]} == {sample}
            for row in market["corrected_orders"]
        ]

        def key(row):
            return tuple(row[k] for k in KEY)

        if Counter(map(key, original[name])) != Counter(map(key, orders)) or len(
            orders
        ) != len(set(map(key, orders))):
            raise ValueError("order keys differ from sealed cohort")
        bykey = {key(r): r for r in orders}
        for old in original[name]:
            if any(old[k] != bykey[key(old)][k] for k in SIGNAL):
                raise ValueError("frozen signal differs")
        updated[name] = [bykey[key(r)] for r in original[name]]
    updated["provenance"] = dict(
        original["provenance"],
        version=2,
        supersedes_hour_sha256=receipt["original_seal_sha256"],
        execution_audit_sha256=fingerprint,
    )
    return (
        json.dumps(updated, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    ).encode()


def atomic(path, body):
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as tmp:
        try:
            tmp.write(body)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def verify(root, path, expected, install=False):
    raw = gzip.decompress(path.read_bytes())
    if sha(raw) != expected:
        raise ValueError("unexpected execution audit SHA256")
    receipt = json.loads(raw)
    if receipt["original_seal_sha256"] != ORIGINAL:
        raise ValueError("unexpected original fingerprint")
    live = root / "hours" / (HOUR + ".json")
    backup = root / "diagnostics" / "first-signals-v1" / live.name
    original_raw = (backup if backup.exists() else live).read_bytes()
    if sha(original_raw) != ORIGINAL:
        raise ValueError("original seal missing or changed")
    updated = revised(json.loads(original_raw), receipt, expected)
    current = live.read_bytes()
    if current not in (original_raw, updated):
        raise ValueError("live seal does not match either verified version")
    result = dict(
        original_sha256=ORIGINAL,
        revised_sha256=sha(updated),
        receipt_sha256=expected,
        installed=current == updated,
    )
    if not install:
        return result
    if not (root / "STOP").is_file():
        raise ValueError("worker must be stopped before correction")
    with (root / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        files = sorted(live.parent.glob("*.json"))
        before = {f.name: sha(f.read_bytes()) for f in files}
        if (
            len(files) != 12
            or before[live.name] != sha(current)
            or not (root / "STOP").is_file()
        ):
            raise ValueError("expected stopped 12-hour prefix has changed")
        for f in files:
            if f != live:
                old = json.loads(f.read_bytes())
                if old.get("events") or old.get("in_sample_events"):
                    raise ValueError("another hour needs an execution audit")
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            atomic(backup, original_raw)
        if backup.read_bytes() != original_raw:
            raise ValueError("failed to preserve original seal")
        if current != updated:
            atomic(live, updated)
        after = {f.name: sha(f.read_bytes()) for f in live.parent.glob("*.json")}
        if after != {**before, live.name: sha(updated)}:
            raise ValueError("unexpected sealed prefix mutation")
        result.update(installed=True, other_unchanged=len(after) - 1)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--receipt", type=Path, default=RECEIPT)
    p.add_argument(
        "--sha256",
        required=True,
        help="expected SHA256 of uncompressed execution receipt",
    )
    p.add_argument("--install", action="store_true")
    args = p.parse_args()
    print(
        json.dumps(
            verify(args.root, args.receipt, args.sha256, args.install), sort_keys=True
        )
    )
