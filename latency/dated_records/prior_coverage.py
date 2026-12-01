"""Inventory earlier Mac C-12 observations for a frozen dated-market catalogue."""

import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path

from latency.rewards.capture import records
from latency.rewards.quoter_account import print_receipt
from latency.run import DATA


def scan(root, markets, start, stop):
    scope = {
        row["condition_id"]: (row["family"], tuple(row["tokens"]))
        for row in markets
        if row["side_binding_valid"]
    }
    totals = Counter(family for family, _ in scope.values())
    observed = defaultdict(set)
    counts = {family: Counter() for family in totals}
    book_minutes = tape_minutes = 0
    manifest = sha256()
    for minute in range(start, stop):
        book_file = root / "minutes" / f"{minute}.jsonl.zst"
        tape_file = root / "trades" / f"{minute}.json.zst"
        signature = [minute, None, None]
        if book_file.is_file():
            sides = defaultdict(set)
            last = {}
            with records(book_file) as rows:
                for row in rows:
                    last = row
                    if row["type"] != "books":
                        continue
                    for book in row["books"]:
                        cid = book["market"]
                        if cid in scope and book["asset_id"] in scope[cid][1]:
                            sides[cid].add(book["asset_id"])
            if (
                last.get("type") != "end"
                or last.get("minute") != minute
                or not last.get("finished_ms")
            ):
                raise ValueError(f"invalid final receipt in book minute {minute}")
            for cid, tokens in sides.items():
                if len(tokens) == 2:
                    family = scope[cid][0]
                    counts[family]["paired_market_minutes"] += 1
                    observed[family].add(cid)
            book_minutes += 1
            signature[1] = sha256(book_file.read_bytes()).hexdigest()
        tape = print_receipt(root, minute)
        if tape is not None:
            tape_minutes += 1
            signature[2] = sha256(tape_file.read_bytes()).hexdigest()
            for _, cid, token, *_ in tape["rewarded_prints"]:
                if cid in scope and token in scope[cid][1]:
                    counts[scope[cid][0]]["matched_public_prints"] += 1
        manifest.update((json.dumps(signature, separators=(",", ":")) + "\n").encode())
    return dict(
        start_utc=datetime.fromtimestamp(start * 60, UTC).isoformat(),
        stop_exclusive_utc=datetime.fromtimestamp(stop * 60, UTC).isoformat(),
        elapsed_minutes=stop - start,
        sealed_book_minutes=book_minutes,
        sealed_public_print_minutes=tape_minutes,
        inputs_sha256=manifest.hexdigest(),
        families={
            family: dict(
                catalog_markets=total,
                markets_seen_with_both_books=len(observed[family]),
                paired_market_minutes=counts[family]["paired_market_minutes"],
                matched_public_prints=counts[family]["matched_public_prints"],
            )
            for family, total in sorted(totals.items())
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path, help="frozen JSON or JSON.gz")
    parser.add_argument("start", type=int, help="inclusive UTC epoch minute")
    parser.add_argument("stop", type=int, help="exclusive UTC epoch minute")
    args = parser.parse_args()
    if args.stop <= args.start:
        parser.error("the end must follow the start")
    opener = gzip.open if args.catalog.suffix == ".gz" else open
    with opener(args.catalog, "rt", encoding="utf-8") as stream:
        catalog = json.load(stream)
    result = scan(DATA / "rewards", catalog["markets"], args.start, args.stop)
    result["catalog_scope_sha256"] = catalog["market_scope_sha256"]
    print(json.dumps(result, indent=2))
