"""Compare the received-minute archive gap to the already sealed C8 public trade tapes."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path

from .aug31_trade_gap import read_hour
from latency.tape_sweep.full_store import market_pages, open_readonly


START = int(datetime(2026, 8, 31, 6, 32, tzinfo=UTC).timestamp())
END = int(datetime(2026, 8, 31, 10, 40, tzinfo=UTC).timestamp())
RECEIPT = Path(__file__).with_suffix(".json")


def digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def utc(epoch):
    return datetime.fromtimestamp(epoch, UTC).isoformat(timespec="seconds")


def archive_masks():
    hours, gap, recovery, proofs = {}, set(), set(), []
    for hour in range(6, 11):
        records, _, proof = read_hour(hour)
        proofs.append(proof)
        hours[hour] = records
        mask = sum(
            1 << i for i in range(32 if hour == 6 else 0, 40 if hour == 10 else 60)
        )
        for cid, (_, _, quotes, trades) in records.items():
            if trades & mask:
                raise ValueError("archive gap now contains trade messages")
            if quotes & mask:
                gap.add("0x" + cid)
            if hour == 10 and trades & (1 << 40):
                recovery.add("0x" + cid)
    return hours, gap, recovery, proofs


def measure():
    hours, gap, recovery, proofs = archive_masks()
    candidates = sorted(gap | recovery)
    samples = {"gap": (gap, START, END), "recovery": (recovery, END, END + 60)}
    counts = {name: Counter() for name in samples}
    witnesses = {name: [] for name in samples}
    enrolled = {name: [] for name in samples}
    loaded_pages = []
    with open_readonly() as db:
        db.execute("BEGIN")
        found = {}
        for offset in range(0, len(candidates), 400):
            part = candidates[offset : offset + 400]
            sql = (
                "SELECT cid,n,pages,family FROM main.markets WHERE cid IN ("
                + ",".join("?" for _ in part)
                + ")"
            )
            found.update((r["cid"], r) for r in db.execute(sql, part))
        for cid, market in sorted(found.items()):
            groups = {
                name: (lo, hi)
                for name, (sample, lo, hi) in samples.items()
                if cid in sample
            }
            first = last = None
            tape_hash = db.execute(
                "SELECT source_sha,tail_sha FROM full.verified WHERE cid=?", (cid,)
            ).fetchone()
            if not tape_hash:
                raise ValueError("selected C8 market lacks a full-tape receipt")
            for i, page in enumerate(market_pages(db, cid)):
                original = db.execute(
                    "SELECT digest,data FROM main.pages WHERE cid=? AND page=?",
                    (cid, i),
                ).fetchone()
                tail = db.execute(
                    "SELECT digest FROM full.pages WHERE cid=? AND page=?", (cid, i)
                ).fetchone()
                proof = dict(
                    page=i,
                    original_page_fingerprint_sha256=original["digest"],
                    kept_payload_sha256=sha256(original["data"] or b"").hexdigest(),
                    tail_payload_sha256=tail["digest"] if tail else None,
                )
                loaded_pages.append(
                    [cid, proof, tape_hash["source_sha"], tape_hash["tail_sha"]]
                )
                if not page:
                    continue
                newest, oldest = page[0][0], page[-1][0]
                first = oldest if first is None else min(first, oldest)
                last = newest if last is None else max(last, newest)
                for name, (lo, hi) in groups.items():
                    counts[name]["tape_rows"] += len(page)
                    if newest < lo or oldest >= hi:
                        continue
                    counts[name]["nonempty_pages_spanning_or_intersecting_window"] += 1
                    for row in page:
                        t, buy, outcome, price, size = row[:5]
                        if not lo <= t < hi:
                            continue
                        epoch = datetime.fromtimestamp(t, UTC)
                        mask = hours[epoch.hour].get(cid[2:], [0] * 4)
                        bit = 1 << epoch.minute
                        witnesses[name].append(
                            dict(
                                utc=utc(t),
                                condition_id=cid,
                                family=market["family"],
                                side="BUY" if buy else "SELL",
                                outcome_index=outcome,
                                price=price,
                                shares=size,
                                archive_quote_in_same_minute=bool(mask[2] & bit),
                                archive_trade_message_in_same_minute=bool(
                                    mask[3] & bit
                                ),
                                page_receipt=proof,
                                source_pages_sha256=tape_hash["source_sha"],
                            )
                        )
            for name, (lo, hi) in groups.items():
                enrolled[name].append(cid)
                counts[name]["verified_pages"] += market["pages"]
                if first is None:
                    counts[name]["empty_verified_tapes"] += 1
                elif last < lo:
                    counts[name]["tape_range_before_window"] += 1
                elif first >= hi:
                    counts[name]["tape_range_after_window"] += 1
                elif first < lo and last >= hi:
                    counts[name]["tape_spans_both_boundaries"] += 1
                else:
                    counts[name]["tape_range_partially_overlaps"] += 1
    results = {}
    for name, (sample, lo, hi) in samples.items():
        hits = sorted(
            witnesses[name],
            key=lambda a: (a["utc"], a["condition_id"], a["page_receipt"]["page"]),
        )
        results[name] = dict(
            utc_half_open=[utc(lo), utc(hi)],
            archive_markets=len(sample),
            archive_cids_sha256=digest(sorted(sample)),
            matched_c8_markets=len(enrolled[name]),
            matched_c8_cids_sha256=digest(sorted(enrolled[name])),
            absent_from_c8=len(sample) - len(enrolled[name]),
            tape_checks=dict(counts[name]),
            public_trade_rows=len(hits),
            distinct_markets_with_public_trades=len({r["condition_id"] for r in hits}),
            public_trade_rows_sha256=digest(hits),
            first_public_trade=hits[0] if hits else None,
        )
    return dict(
        archive="C11 receive-minute masks, crypto partition; 2026-08-31 UTC",
        c8="Sealed Data API v2/trades taker-only pages; provider timestamps, seconds",
        interpretation="Absence is limited to the matched C8 sample. An equal-minute archive flag does not establish message identity or arrival order.",
        archive_parts=proofs,
        overlap_between_archive_cohorts=len(gap & recovery),
        distinct_verified_c8_markets=len(found),
        distinct_verified_pages=len(loaded_pages),
        checked_page_chain_sha256=digest(loaded_pages),
        **results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the published deterministic receipt",
    )
    args = parser.parse_args()
    result = measure()
    if args.check:
        if result != json.loads(RECEIPT.read_bytes()):
            raise SystemExit("receipt differs")
        print("verified", digest(result))
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
