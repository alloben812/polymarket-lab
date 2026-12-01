"""Summarize sealed C12 coverage, quoted CID-minutes and competition scores for a UTC interval."""

import argparse
from collections import Counter, defaultdict, deque
from contextlib import closing
from datetime import datetime
import json
import sqlite3

from .capture import records
from .coverage_0730 import ROOT, utc
from .protocol_report import multi_rate
from .quoter_probe import read_receipt
from .quoter_selection import read_snapshot
from .quoter_store import unpack
from .quoter_variants import account_home


def minute(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None or dt.second or dt.microsecond:
        raise argparse.ArgumentTypeError("supply an exact minute with a UTC offset")
    return int(dt.timestamp()) // 60


def competition(path, tick, finished):
    snap = read_snapshot(path, tick, finished)
    seen = {"multi": {}, "current": {}}
    with records(path, skip_books=True) as rows:
        for row in rows:
            kind = row["type"]
            if kind not in seen:
                continue
            for r in row["markets"] if kind == "multi" else row["configs"]:
                rate = multi_rate(r, tick) if kind == "multi" else float(r["total_daily_rate"])
                cid = r["condition_id"]
                seen[kind][cid] = seen[kind].get(cid, 0) | (2 if rate >= 20 else 1)
    markets = snap["markets"]
    selected = [m for m in markets.values() if m["rate"] >= 20]
    crossing = [cid for cid, flags in (seen["current"] | seen["multi"]).items() if flags == 3]
    return dict(listed_selected=len(selected), unknown=sum(m["observed_competitor"] is None for m in selected),
                threshold_ambiguous_included=sum(markets.get(cid, {}).get("rate", 0) >= 20 for cid in crossing),
                threshold_ambiguous_excluded=sum(markets.get(cid, {}).get("rate", 0) < 20 for cid in crossing))


def paper(start, stop):
    samples = defaultdict(set)
    counts = Counter()
    for name in "ABV":
        path = account_home(ROOT / "quoter", name) / "paper.sqlite"
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT minute,records FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
                              (start, stop)).fetchall()
        if [t for t, _ in rows] != list(range(start, stop)):
            raise ValueError(f"incomplete accounting for strategy {name}")
        for tick, blob in rows:
            for r in unpack(blob):
                if r["kind"] == "sample":
                    key = "unknown" if r["reward_usd"] is None else "known"
                    if (key == "unknown") != (r["status"] == "unknown"):
                        raise ValueError("sample status differs from amount")
                    samples[tick, r["cid"]].add(key)
                    counts[key] += 1
    return dict(observations=dict(counts), distinct_cid_minutes=len(samples),
                distinct_by_status=dict(Counter("+".join(sorted(v)) for v in samples.values())))


def window(start, stop, recovery=3):
    if stop <= start or recovery < 0:
        raise ValueError("invalid interval")
    ledger = {}
    with (ROOT / "coverage.jsonl").open() as stream:
        for line in stream:
            r = json.loads(line)
            if r["minute"] >= stop + recovery:
                break
            if r["minute"] in ledger:
                raise ValueError("duplicate coverage minute")
            ledger[r["minute"]] = r

    def total(i):
        rows = [ledger[t] for t in range(i, i + stop - start)]
        return dict(both_books=sum(x["both_books"] for x in rows), listed=sum(x["eligible"] for x in rows),
                    zero_pair_minutes=sum(x["both_books"] == 0 for x in rows))

    # Build all complete, consecutive baseline windows ending before or at the measured start.
    width = stop - start
    recent = deque()
    pairs = listed = zeros = windows = max_zeros = 0
    reference = None
    for t in sorted(k for k in ledger if k < start):
        if recent and t != recent[-1][0] + 1:
            recent.clear()
            pairs = listed = zeros = 0
        row = ledger[t]
        item = t, row["both_books"], row["eligible"], int(row["both_books"] == 0)
        recent.append(item)
        pairs, listed, zeros = pairs + item[1], listed + item[2], zeros + item[3]
        if len(recent) > width:
            _, old_pairs, old_listed, old_zeros = recent.popleft()
            pairs, listed, zeros = pairs - old_pairs, listed - old_listed, zeros - old_zeros
        if len(recent) == width and listed:
            windows += 1
            max_zeros = max(max_zeros, zeros)
            if reference is None or pairs * reference["listed"] < listed * reference["both_books"]:
                reference = dict(both_books=pairs, listed=listed, zero_pair_minutes=zeros)
                worst = recent[0][0]
    if reference:
        reference = dict(windows=windows, minimum_start_utc=utc(worst * 60000),
                         minimum=reference, maximum_zero_pair_minutes=max_zeros)
    groups = defaultdict(Counter)
    complete = Counter()
    zero = []
    for tick in range(start, stop):
        row = ledger[tick]
        path = ROOT / "minutes" / f"{tick}.jsonl.zst"
        with records(path, skip_books=True) as stream:
            end, = [r for r in stream if r["type"] == "end"]
        if any(end.get(k) != row.get(k) for k in ("minute", "both_books", "eligible", "finished_ms", "multi_closed", "universe_closed")):
            raise ValueError("coverage log disagrees with sealed minute")
        group = "both_lists_complete" if row["multi_closed"] and row["universe_closed"] else "partial_lists"
        groups[group].update(competition(path, tick, row["finished_ms"]))
        complete.update(current=bool(row["universe_closed"]), multi=bool(row["multi_closed"]))
        if not row["both_books"]:
            zero.append(utc(tick * 60000))
    following = []
    for tick in range(stop, stop + recovery):
        row = ledger[tick]
        probe = read_receipt(ROOT / "quoter", tick)
        following.append(dict(utc=utc(tick * 60000), both_books=row["both_books"], listed=row["eligible"],
                              targeted_requested=probe["requested_markets"], targeted_accepted=probe["valid_pairs"]))
    combined = Counter()
    for group in groups.values():
        combined.update(group)
    return dict(start_utc=utc(start * 60000), stop_exclusive_utc=utc(stop * 60000), all_pairs=total(start),
                zero_pair_minutes_utc=zero, earlier_nonoverlapping_with_target=reference,
                completed_lists=dict(complete), paper_samples=paper(start, stop),
                R20_definition="Observed CID-minute with selected daily rate >=20 (multi, else current); unknown if observed_competitor is null. Unseen CIDs have no denominator entry.",
                R20_all=dict(combined), R20_by_list_coverage=groups, next_minutes=following)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=minute)
    parser.add_argument("stop", type=minute)
    parser.add_argument("--recovery-minutes", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(window(args.start, args.stop, args.recovery_minutes), indent=2, sort_keys=True, allow_nan=False))
