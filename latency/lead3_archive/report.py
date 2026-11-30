"""Reproduce independent aggregate reports from verified daily checkpoints."""

from collections import Counter
from datetime import UTC, datetime, timedelta
import argparse
import gzip
import heapq
from decimal import Decimal
from hashlib import sha256
import json

from .catalog import FIRST, LAST, database, status
from latency.run import write_json
from .net import ARCHIVE_REVISION, DATA, protect
from .scoring import summarize
from .prefix import certify


def entries(item, shift):
    meta = item["market"]
    base = {
        k: meta[k]
        for k in ("condition_id", "slug", "asset", "cluster", "end_ms", "market_type")
    }
    base["actual_fee"] = meta.get("actual_fee")
    for row in item["grids"][shift]["rows"]:
        if isinstance(row, list):
            start, state, count = row
            if count < 1:
                raise ValueError("invalid repeated poll count")
            for i in range(count):
                if i % 256 == 0:
                    protect()
                yield {**base, "status": state, "t_d": start + i * 5000}
        else:
            yield {**base, **row}


def read_items(doc):
    protect()
    tape = DATA / "days" / doc["decision_file"]
    if sha256(tape.read_bytes()).hexdigest() != doc["decision_sha256"]:
        raise ValueError("sealed decisions failed checksum")
    with gzip.open(tape, "rt") as f:
        for line in f:
            yield json.loads(line)


def streams(files, shift):
    # End-date membership and decision-time order can cross a UTC boundary.
    for doc in files:
        for item in read_items(doc):
            yield entries(item, shift)


def ordered_rows(files, shift, horizon):
    """Only keep previously overlapping days and one day of look-ahead in memory."""
    heap = []

    def key(r):
        return r["t_d"], r["condition_id"]

    def advance(ix, it):
        row = next(it, None)
        if row is not None and row["t_d"] < horizon:
            heapq.heappush(heap, (key(row), ix, row, it))

    def drain(boundary):
        while heap and heap[0][0][0] < boundary:
            _, ix, row, it = heapq.heappop(heap)
            yield row
            advance(ix, it)

    for ix, doc in enumerate(files):
        start = datetime.fromisoformat(doc["day"]).replace(tzinfo=UTC)
        earliest = int(start.timestamp() * 1000) - 3_600_000
        yield from drain(earliest)
        advance(ix, heapq.merge(*streams([doc], shift), key=key))
    yield from drain(horizon)


def checkpoint_source(receipts, bounds):
    """All days used in one verdict must belong to the same observed archive."""
    if not receipts or not bounds:
        return None
    source = receipts[0].get("source")
    if (
        not isinstance(source, dict)
        or source.get("archive_revision") != ARCHIVE_REVISION
    ):
        return None
    if not all(
        source.get(key) for key in ("runtime_sha256", "protocol", "fair", "stats")
    ):
        return None
    if any(
        r.get("source") != source or r.get("published_bounds") != bounds
        for r in receipts
    ):
        return None
    return source


def report(shift=0):
    days = sorted((DATA / "days").glob("????-??-??.json"))
    receipts = [json.loads(p.read_bytes()) for p in days]
    coverage_dates = {
        str(FIRST + timedelta(days=i)) for i in range((LAST - FIRST).days + 1)
    }
    bounds_path = DATA / "archive-boundaries.json"
    bounds = json.loads(bounds_path.read_bytes()) if bounds_path.is_file() else None
    source = checkpoint_source(receipts, bounds)
    outside = Counter(x["reason"] for doc in receipts for x in doc["excluded"])
    bbo = Counter()
    for r in receipts:
        bbo.update(r["grids"][shift]["bbo"])
    unknown = sum(r["grids"][shift]["unmeasured"] for r in receipts)
    db = database()
    coverage = {r["day"] for r in receipts} == coverage_dates
    errors = [e for r in receipts for e in r["unavailable_hours"]]
    uncovered = sum(len(r["no_canonical"]) for r in receipts)
    official_unresolved = [s for r in receipts for s in r["unresolved"]]
    snapshot = status(db)
    complete = (
        coverage
        and source is not None
        and bounds["end_ms"]
        >= int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
        and not errors
        and not uncovered
        and not any(r.get("opening_evidence", {}).get("conflict", 0) for r in receipts)
        and not unknown
        and snapshot["rejected"] == 0
    )
    # Earliest unprocessed date determines the conservative elapsed calendar time.
    d = FIRST
    days_done = {r["day"] for r in receipts}
    while str(d) in days_done:
        d += timedelta(days=1)
    as_of = int(datetime.combine(d, datetime.min.time(), tzinfo=UTC).timestamp() * 1000)

    def score(proven, matched, checked):
        # Discovery sample was [2026-10-20 00:00 UTC, 2026-11-25 00:00 UTC).
        return summarize(
            ordered_rows(receipts, shift, as_of),
            ordered=True,
            as_of_ms=as_of,
            coverage_complete=proven,
            bbo_matched=matched,
            bbo_checked=checked,
            discovery_start="2026-10-20",
            discovery_end="2026-11-24",
        )

    result = score(False, bbo["matched"], sum(bbo.values()))
    prefix = certify(
        result, receipts, bounds, db, shift, checkpoint_source, read_items, entries
    )
    if prefix["cutoff"] is not None:
        result = score(
            prefix["coverage_proven"], prefix["bbo_matched"], prefix["bbo_checked"]
        )
    recorded_fee_count = 0
    pnl_at_actual_fee = Decimal(0)
    for row in ordered_rows(receipts, shift, as_of):
        if (
            row["status"] != "filled"
            or row.get("won") is None
            or row.get("actual_fee") is None
        ):
            continue
        # This diagnostic is deliberately reported for every observed filled
        # entry with a Gamma rate. The decision and official verdict stay frozen.
        recorded_fee_count += 1
        cost = Decimal(row.get("cost_usd_gamma_rate", row["cost_usd"]))
        pnl_at_actual_fee += (Decimal(row["shares"]) if row["won"] else 0) - cost
    return dict(
        grid_shift_s=shift,
        observed_resolved_fills_with_gamma_fee=recorded_fee_count,
        net_at_observed_gamma_fee_usd=float(pnl_at_actual_fee)
        if recorded_fee_count
        else None,
        days_processed=len(receipts),
        published_bounds=bounds,
        checkpoint_source=source,
        prefix_certificate=prefix,
        full_period_coverage_complete=bool(complete),
        excluded_window_counts=dict(outside),
        expected_days=len(coverage_dates),
        catalog=snapshot,
        unmeasured_polls=unknown,
        unavailable_hours=errors,
        missing_canonical=uncovered,
        officially_unresolved=official_unresolved,
        bbo=dict(bbo),
        **result,
    )


def write_reports():
    for shift in range(5):
        protect()
        write_json(DATA / f"report-grid-{shift}.json", report(shift))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--shift", type=int, choices=range(5), default=0)
    args = p.parse_args()
    print(json.dumps(report(args.shift), indent=2, allow_nan=False))
