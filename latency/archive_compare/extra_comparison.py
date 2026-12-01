"""Two locally selected basketball and weather windows independent of the accepted cohort."""

import argparse
from datetime import UTC, datetime
import fcntl
from hashlib import sha256
import json
from pathlib import Path

from latency.book_gate.part_b_net import Reader
from latency.clock_quality import ClockSeries, bound
from latency.disk_policy import RECORDER_STOP
from latency.disk_usage import allocated_bytes
from latency.run import DATA, write_json

from .metrics import Event, compare
from .november_report import bracket
from .runner import OUT, archive_rows, local_rows

HERE = Path(__file__).resolve().parent
PLAN = HERE / "extra_windows.json"
RECEIPT = HERE / "extra_archive.json"
KINDS = ("last_trade_price", "book")


def frozen():
    raw = PLAN.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def serial(e):
    content = [e.identity[0].hex()] if e.kind == "book" else list(e.identity)
    return dict(
        kind=e.kind,
        token=e.token,
        venue_ms=e.venue_ms,
        receive_ns=e.receive_ns,
        content=content,
        quote=e.quote,
    )


def from_receipt(r):
    kind = r["kind"]
    if kind not in KINDS:
        raise ValueError("unexpected receipt type")
    content = (
        (bytes.fromhex(r["content"][0]),) if kind == "book" else tuple(r["content"])
    )
    return Event(
        r["token"],
        kind,
        r["venue_ms"],
        r["receive_ns"],
        content,
        None if r["quote"] is None else tuple(r["quote"]),
    )


def validate(doc, plan, digest):
    if (
        doc["plan_sha256"] != digest
        or doc["manifest_sha256"] != plan["manifest_sha256"]
        or doc["revision"] != plan["revision"]
        or not doc["market_index_verified"]
    ):
        raise ValueError("archive receipt does not match frozen windows and index")
    for s in plan["samples"]:
        cid = s["condition_id"][2:]
        rows = doc["records"][cid]
        for k in KINDS:
            if sum(r["kind"] == k for r in rows) != doc[
                "selected_interval_rows_by_condition_and_kind"
            ][cid].get(k, 0):
                raise ValueError("event count differs from interval receipt")
        if any(
            r["token"] not in s["tokens"]
            or not s["venue_start_ms"] <= r["venue_ms"] < s["venue_end_ms"]
            for r in rows
        ):
            raise ValueError("event outside registered window or tokens")


def fetch():
    dest = OUT / "extra_archive.json"
    plan, digest = frozen()
    with (OUT / "extra_archive.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if dest.exists():
            validate(json.loads(dest.read_bytes()), plan, digest)
            return dest
        reader = Reader("c11-extra-windows")

        def progress(**kw):
            write_json(
                OUT / "extra_progress.json",
                dict(**kw, updated_utc=datetime.now(UTC).isoformat()),
            )

        if allocated_bytes(DATA) >= RECORDER_STOP:
            raise RuntimeError("shared disk guard")
        reader.progress = progress
        groups, proof = archive_rows(
            plan["hour"], plan["samples"], plan["revision"], reader
        )
        rows = {
            cid.hex(): [serial(e) for e in stream if e.kind in KINDS]
            for cid, stream in groups.items()
        }
        doc = dict(
            plan_sha256=digest,
            **proof,
            records=rows,
            archive_requests=reader.requests,
            archive_bytes=reader.bytes,
        )
        validate(doc, plan, digest)
        write_json(dest, doc)
        return dest


def compare_windows(path):
    plan, digest = frozen()
    doc = json.loads(path.read_bytes())
    validate(doc, plan, digest)
    result = []
    for s in plan["samples"]:
        seg = s["source_segment"]
        for suffix, field in (
            ("book.jsonl.gz", "book_sha256"),
            ("manifest.json", "local_manifest_sha256"),
        ):
            if (
                sha256((OUT / "local" / f"{seg}-{suffix}").read_bytes()).hexdigest()
                != s[field]
            ):
                raise ValueError("local tape or manifest differs from frozen plan")
        mac, notes = local_rows({"source_segment": seg}, s)
        arc = [from_receipt(r) for r in doc["records"][s["condition_id"][2:]]]
        lo, hi = s["venue_start_ms"], s["venue_end_ms"]
        series = ClockSeries.read(lo, hi, DATA / "mac-clock")
        anchors = bracket(series.rows, series.ends, lo, hi)
        clock = dict(
            status=series.classify(lo, hi),
            neighboring_samples=[
                dict(end_ms=r["end_ms"], bound_ms=bound(r)) for r in anchors
            ],
        )
        result.append(
            dict(
                slug=s["slug"],
                mac_clock=clock,
                **notes,
                types={
                    kind: compare(
                        [e for e in mac if e.kind == kind],
                        [e for e in arc if e.kind == kind],
                    )
                    for kind in KINDS
                },
            )
        )
    return dict(
        plan_sha256=digest,
        archive_receipt_sha256=sha256(path.read_bytes()).hexdigest(),
        samples=result,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("fetch", "verify"))
    args = cli.parse_args()
    if args.action == "fetch":
        path = fetch()
        print(path)
    else:
        path = RECEIPT if RECEIPT.is_file() else OUT / "extra_archive.json"
        print(json.dumps(compare_windows(path), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
