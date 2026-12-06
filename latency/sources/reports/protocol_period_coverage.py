"""Audit the inputs to the 30 November–6 December 2026 source/market report."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import time

from latency.book_gate.part_b_net import transfer_lock
from latency.sources.watcher import DATA, END


def stamp(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def measure():
    if time.time() < END:
        raise ValueError("The registered source observation period is still open")
    input_hash = sha256()

    def read(path):
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        input_hash.update(f"{path.relative_to(DATA)} {digest}\n".encode())
        return json.loads(raw), digest

    end = int(END * 1000)
    chunks = sorted(
        p for p in DATA.iterdir() if p.name.isdecimal() and int(p.name) < end
    )
    reduction_ids = {
        p.stem for p in (DATA / "reduced").glob("*.json") if int(p.stem) < end
    }
    if not chunks:
        raise ValueError("No source segments found in the registered period")
    if {p.name for p in chunks} != reduction_ids:
        raise ValueError("Mismatch between segment directories and reductions")
    periods = []
    bindings = defaultdict(set)
    facts = {}
    errors = Counter()
    supplements = legacy = fact_rows = 0
    for folder in chunks:
        seal, _ = read(folder / "done.json")
        manifest, manifest_hash = read(folder / "manifest.json")
        name = folder.name + ".json"
        reduced, _ = read(DATA / "reduced" / name)
        start, stop = int(folder.name), seal["end"]
        if not (
            start == manifest["start"] == reduced["start"]
            and start <= stop == reduced["end"]
        ):
            raise ValueError(f"Segment boundary mismatch in {name}")
        if manifest_hash != reduced["manifest_sha256"]:
            raise ValueError(f"Manifest hash mismatch in {name}")
        sidecar = DATA / "first_reaction" / name
        if sidecar.is_file():
            supplement, _ = read(sidecar)
            if (
                supplement["manifest_sha256"] != manifest_hash
                or supplement["book_sha256"] != reduced["files"]["book.jsonl.gz"]
            ):
                raise ValueError(f"Market data reference mismatch in {name}")
            supplements += 1
        periods.append((start, min(stop, end)))
        legacy += reduced.get("source_activity") is None
        errors.update(seal["errors"])
        for market in manifest["markets"]:
            bindings[market["family"]].add(market["condition_id"])
        for row in reduced["facts"]:
            if row["received_ms"] < end:
                fact_rows += 1
                facts.setdefault((row["condition_id"], row["source"], row["key"]), row)

    merged = []
    for start, stop in sorted(periods):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], stop)
        else:
            merged.append([start, stop])

    gap_receipt = Path(__file__).with_name("2026-12-01-1147Z-recorder-recovery.json")
    gap = json.loads(gap_receipt.read_bytes())
    before, after = (gap[key]["book"] for key in ("previous", "resumed"))
    excluded = [(before["last_received_ms"], after["first_received_ms"])]
    excluded.extend(
        (g["before_ms"], g["after_ms"])
        for g in after["interruptions_between_market_frames"]
    )

    groups = defaultdict(list)
    for row in facts.values():
        groups[row["family"], row["source"], row["independent"]].append(row)
    by_source = []
    for (family, source, independent), rows in sorted(groups.items()):
        by_source.append(
            dict(
                family=family,
                source=source,
                independent=independent,
                events=len({r["event"] for r in rows}),
                moments=len({(r["event"], r.get("moment", r["key"])) for r in rows}),
                contract_facts=len(rows),
                receipt_depth_known=sum(
                    r.get("old_usd_at_receipt") is not None for r in rows
                ),
                receipt_depth_positive=sum(
                    (r.get("old_usd_at_receipt") or 0) > 0 for r in rows
                ),
                arrival_depth_known=sum(
                    r.get("old_usd_at_arrival") is not None for r in rows
                ),
                arrival_depth_positive=sum(
                    (r.get("old_usd_at_arrival") or 0) > 0 for r in rows
                ),
                paper_known={
                    budget: sum(
                        (r.get("paper") or {}).get(budget) is not None for r in rows
                    )
                    for budget in ("20", "50")
                },
            )
        )
    return dict(
        protocol_end_utc=stamp(end),
        first_segment_utc=stamp(merged[0][0]),
        last_seal_utc=stamp(merged[-1][1]),
        segments=len(periods),
        segment_union_ms=sum(stop - start for start, stop in merged),
        elapsed_from_first_segment_ms=end - merged[0][0],
        tail_without_segments_ms=end - merged[-1][1],
        legacy_without_source_counts=legacy,
        verified_sidecars=supplements,
        segment_error_counts=dict(errors),
        segment_input_set_sha256=input_hash.hexdigest(),
        distinct_conditions=len(set().union(*bindings.values())),
        bound_conditions_by_family={
            group: len(ids) for group, ids in sorted(bindings.items())
        },
        reported_fact_rows=fact_rows,
        distinct_contract_facts=len(facts),
        by_source=by_source,
        known_market_gaps=[
            dict(
                last_frame_utc=stamp(lo),
                first_recovered_frame_utc=stamp(hi),
                duration_ms=hi - lo,
                facts_received_inside=sum(
                    lo < r["received_ms"] < hi for r in facts.values()
                ),
            )
            for lo, hi in excluded
        ],
    )


if __name__ == "__main__":
    with transfer_lock(DATA.parent):
        print(json.dumps(measure(), ensure_ascii=False, indent=2))
