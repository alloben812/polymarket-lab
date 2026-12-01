"""Reproduce 4.4 market and source coverage around the December 1 recorder restart."""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path

from .beijing_8c_check import ROOT
from .london_11c_check import records

PREVIOUS = 1796124760732
RESUMED = 1796125624561
REPORT = Path(__file__).with_name("2026-12-01-1147Z-recorder-recovery.json")
WITNESS_SHA = "e813d04093e3ee9b2f8f0c07edef5e5ead9a6297c9bd552015c330d7500986c4"
WITNESS_CANONICAL = "3b029c6b5b30b51415bdc7d180f72acc5fdc79ae913b24c5ed3817ee88aba61d"


def fingerprint(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def market_activity(path, tokens):
    kinds, first_books, book_rows = Counter(), {}, 0
    first_market = last_market = first_print = None
    segments, gaps, interruptions = [], [], []
    pending_gap = False
    for row in records(path):
        kind, at = row["t"], row["ms"]
        if kind == "segment":
            segments.append(at)
        if kind == "gap":
            gaps.append({"at_ms": at, "reason": row["reason"]})
            pending_gap = True
        if kind != "market":
            continue
        event = row["e"]
        token, event_type = event["asset_id"], event["event_type"]
        if token not in tokens:
            raise ValueError("Event outside registered token list")
        if last_market is not None and at < last_market:
            raise ValueError("Market receive clock reversed")
        if first_market is None:
            first_market = at
        if pending_gap:
            interruptions.append({"before_ms": last_market, "after_ms": at})
            pending_gap = False
        last_market = at
        kinds[event_type] += 1
        if (
            event_type == "book"
            and isinstance(event["bids"], list)
            and isinstance(event["asks"], list)
        ):
            first_books.setdefault(token, at)
            if at == first_market:
                book_rows += 1
        if event_type == "last_trade_price" and first_print is None:
            first_print = at
    return dict(
        first_received_ms=first_market,
        last_received_ms=last_market,
        first_print_ms=first_print,
        segments_ms=segments,
        gap_markers=gaps,
        interruptions_between_market_frames=interruptions,
        ended_in_gap=pending_gap,
        first_frame_snapshot_rows=book_rows,
        first_frame_snapshot_tokens=sum(
            t == first_market for t in first_books.values()
        ),
        tokens_with_snapshot=len(first_books),
        kinds=dict(kinds),
    )


def source_activity(path):
    kinds, gaps = Counter(), Counter()
    first, last = {}, {}
    for row in records(path):
        kind, at = row["t"], row["ms"]
        kinds[kind] += 1
        if kind == "gap":
            gaps[row.get("reason", "unknown")] += 1
        first[kind] = min(first.get(kind, at), at)
        last[kind] = max(last.get(kind, at), at)
    return dict(rows=dict(kinds), first_ms=first, last_ms=last, gap_reasons=dict(gaps))


def chunk(stamp):
    folder = ROOT / str(stamp)
    done = json.loads((folder / "done.json").read_bytes())
    reduced = json.loads((ROOT / "reduced" / f"{stamp}.json").read_bytes())
    manifest = json.loads((folder / "manifest.json").read_bytes())
    markets = {r["condition_id"]: r for r in manifest["markets"]}
    tokens = {t for r in markets.values() for t in r["tokens"].values()}
    if (
        len(markets) != len(manifest["markets"])
        or len(tokens) != 2 * len(markets)
        or manifest["start"] != stamp
        or done["end"] != reduced["end"]
        or done["errors"]
    ):
        raise ValueError("Unexpected market manifest or incomplete interval")
    files = {path.name: fingerprint(path) for path in folder.glob("*.gz")}
    manifest_sha = fingerprint(folder / "manifest.json")
    if files != reduced["files"] or manifest_sha != reduced["manifest_sha256"]:
        raise ValueError("Sealed source evidence differs from reduction")
    sources = {
        name.split(".")[0]: source_activity(folder / name)
        for name in files
        if name != "book.jsonl.gz"
    }
    saved_counts = {
        name: row["counts"]
        for name, row in reduced["source_activity"]["2026-12-01"].items()
    }
    if {name: row["rows"] for name, row in sources.items()} != saved_counts:
        raise ValueError("Public source counts differ from reduction")
    summary = dict(
        start_ms=stamp,
        done_ms=done["end"],
        errors=done["errors"],
        markets=len(markets),
        tokens=len(tokens),
        families=dict(Counter(m["family"] for m in markets.values())),
        sha256=dict(
            manifest=manifest_sha, done=fingerprint(folder / "done.json"), streams=files
        ),
        book=market_activity(folder / "book.jsonl.gz", tokens),
        sources=sources,
        source_facts_after_deduplication=len(reduced["facts"]),
    )
    return summary, markets.keys()


def audit(witness):
    canonical = json.dumps(witness, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(canonical).hexdigest() != WITNESS_CANONICAL:
        raise ValueError("Intervention witness changed")
    present = sorted(
        int(f.name)
        for f in ROOT.iterdir()
        if f.name.isdigit() and PREVIOUS <= int(f.name) <= RESUMED
    )
    if present != [PREVIOUS, RESUMED] or str(PREVIOUS) != witness["last_chunk"]:
        raise ValueError("The registered intervals are not consecutive")
    before, old_ids = chunk(PREVIOUS)
    after, new_ids = chunk(RESUMED)
    restart = round(datetime.fromisoformat(witness["kickstart_utc"]).timestamp() * 1000)
    previous = before["book"]["last_received_ms"]
    first = after["book"]["first_received_ms"]
    if (
        not previous
        <= before["done_ms"]
        <= witness["guard"]["at"]
        <= restart
        <= RESUMED
        <= first
    ):
        raise ValueError("Recorder timeline is inconsistent")
    return dict(
        witness_raw_sha256=WITNESS_SHA,
        restart_witness=witness,
        previous=before,
        resumed=after,
        condition_ids=dict(
            retained=len(old_ids & new_ids),
            removed=len(old_ids - new_ids),
            added=len(new_ids - old_ids),
        ),
        elapsed_ms=dict(
            last_to_first_market=first - previous,
            restart_to_first_market=first - restart,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--witness", type=Path, help="Original restart witness")
    path = parser.parse_args().witness
    if path is None:
        witness = json.loads(REPORT.read_bytes())["restart_witness"]
    else:
        if fingerprint(path) != WITNESS_SHA:
            raise ValueError("Original restart witness SHA-256 differs")
        witness = json.loads(path.read_bytes())
    print(json.dumps(audit(witness), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
