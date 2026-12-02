"""Look for public taker trades in the Aug 31 06:32 UTC gap outside the crypto partition."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from latency.tape_sweep.full_store import market_pages, open_readonly, require_complete
from .aug31_public_tapes import digest, utc
from .aug31_trade_gap import read_sources

HOUR = "2026-08-31T06"
BASE = int(datetime(2026, 8, 31, 6, tzinfo=UTC).timestamp())
GAP = BASE + 32 * 60
WIDTH = 28 * 60
FIRST = GAP - WIDTH
END = GAP + 2 * WIDTH
MASK_ROOT = "216eb6276e40ea72595b8dfafa141725bfe115d0d73e43869cc2f3b16af19189"


def select_cohort():
    manifest, _, crypto_mask, crypto_ref = read_sources(HOUR, "crypto")
    categories = sorted(item["category"] for item in manifest["files"])
    if len(set(categories)) != 17 or len(categories) != 17:
        raise ValueError("Expected 17 distinct categories in the pinned manifest")
    before = (1 << 32) - 1
    during = ((1 << 60) - 1) ^ before
    crypto = set(crypto_mask["markets"])
    refs = {"crypto": crypto_ref}
    tags, quote_bits = defaultdict(set), {}
    excluded = set()
    for category in categories:
        if category == "crypto":
            continue
        _, _, mask, refs[category] = read_sources(HOUR, category)
        for cid, (_, _, quotes, trades) in mask["markets"].items():
            if trades & during:
                raise ValueError("Archive gap contains a trade message")
            if not (trades & before and quotes & during):
                continue
            if cid in crypto:
                excluded.add(cid)
                continue
            key = "0x" + cid
            tags[key].add(category)
            quote_bits[key] = quote_bits.get(key, 0) | quotes
    if digest(refs) != MASK_ROOT:
        raise ValueError("Pinned archive masks changed")
    return tags, quote_bits, len(excluded)


def measure():
    with transfer_lock(DATA):
        tags, quote_bits, excluded = select_cohort()
    rows = [0] * 3
    markets = [set() for _ in rows]
    minutes = [set() for _ in rows]
    stamps = [[] for _ in rows]
    spans = Counter()
    category_gap_rows = Counter()
    pages = total = same_minute = 0
    first_after = None
    first_minute_markets = set()
    first_minute_rows = 0
    with open_readonly() as db:
        db.execute("BEGIN")
        with transfer_lock(DATA):
            require_complete(db)
            tapes = [
                tuple(r)
                for r in db.execute(
                    "SELECT cid,source_sha,tail_sha FROM full.verified ORDER BY cid"
                )
                if r["cid"] in tags
            ]
        for cid, _, _ in tapes:
            oldest = newest = None
            # Release the shared archive lock before moving to the next full tape.
            with transfer_lock(DATA):
                for page in market_pages(db, cid):
                    pages += 1
                    total += len(page)
                    if not page:
                        continue
                    if newest is None:
                        newest = page[0][0]
                    oldest = page[-1][0]
                    for trade in page:
                        when = trade[0]
                        if when >= GAP:
                            minute = when // 60
                            if first_after is None or minute < first_after // 60:
                                first_after = when
                                first_minute_markets.clear()
                                first_minute_rows = 0
                            if minute == first_after // 60:
                                first_after = min(first_after, when)
                                first_minute_markets.add(cid)
                                first_minute_rows += 1
                        if not FIRST <= when < END:
                            continue
                        i = (when - FIRST) // WIDTH
                        rows[i] += 1
                        markets[i].add(cid)
                        minutes[i].add(when // 60)
                        stamps[i].append(when)
                        if i == 1:
                            category_gap_rows.update(tags[cid])
                            same_minute += bool(
                                quote_bits[cid] & (1 << ((when - BASE) // 60))
                            )
            if oldest is not None:
                spans["gap"] += oldest < GAP and newest >= GAP + WIDTH
                spans["all_three_windows"] += oldest < FIRST and newest >= END

    windows = []
    for i, label in enumerate(("before", "gap", "after")):
        lo = FIRST + i * WIDTH
        windows.append(
            dict(
                window=label,
                utc_half_open=[utc(lo), utc(lo + WIDTH)],
                public_rows=rows[i],
                distinct_markets=len(markets[i]),
                distinct_minutes=len(minutes[i]),
                first_trade_utc=utc(min(stamps[i])) if stamps[i] else None,
                last_trade_utc=utc(max(stamps[i])) if stamps[i] else None,
            )
        )
    return dict(
        archive_mask_bundle_sha256=MASK_ROOT,
        noncrypto_categories=16,
        archive_qualifying_markets=len(tags),
        excluded_crypto_overlaps=excluded,
        cohort_sha256=digest(sorted(tags)),
        sealed_overlapping_markets=len(tapes),
        missing_from_sealed_tapes=len(tags) - len(tapes),
        tape_roots_sha256=digest(tapes),
        verified_pages=pages,
        full_tape_rows_checked=total,
        tapes_spanning=spans,
        matched_categories=sorted(set().union(*(tags[cid] for cid, *_ in tapes))),
        windows=windows,
        first_public_trade_at_or_after_gap_start=dict(
            utc=utc(first_after) if first_after is not None else None,
            markets_in_that_utc_minute=len(first_minute_markets),
            rows_in_that_utc_minute=first_minute_rows,
        ),
        gap_rows_with_same_market_archive_quote_in_same_minute=same_minute,
        gap_rows_by_qualifying_archive_category=category_gap_rows,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), sort_keys=True, indent=2))
