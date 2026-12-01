"""Compare three adjacent 15-minute windows on the sealed C8 sports and weather tapes."""

from datetime import UTC, datetime
import json

from latency.tape_sweep.full_store import market_pages, open_readonly

from .aug31_public_tapes import digest, utc
from .aug31_trade_gap import read_sources


START = int(datetime(2026, 8, 31, 0, 30, tzinfo=UTC).timestamp())
STEP = 15 * 60
END = START + 3 * STEP


def compare(db, category):
    _, _, mask, source = read_sources("2026-08-31T00", category)
    before = (1 << 45) - 1
    during = ((1 << 60) - 1) ^ before
    cohort = set()
    for cid, (_, _, quote_minutes, trade_minutes) in mask["markets"].items():
        if trade_minutes & during:
            raise ValueError(f"Unexpected archive print in {category} during the gap")
        if trade_minutes & before and quote_minutes & during:
            cohort.add("0x" + cid)

    rows = [0, 0, 0]
    markets = [set(), set(), set()]
    times = [[], [], []]
    tapes = []
    pages = total = spans_gap = 0
    for sealed in db.execute(
        "SELECT cid,source_sha,tail_sha FROM full.verified ORDER BY cid"
    ):
        cid = sealed["cid"]
        if cid not in cohort:
            continue
        tapes.append(tuple(sealed))
        oldest = newest = None
        for page in market_pages(db, cid):
            pages += 1
            total += len(page)
            if not page:
                continue
            if newest is None:
                newest = page[0][0]
            oldest = page[-1][0]
            if oldest >= END or page[0][0] < START:
                continue
            for trade in page:
                timestamp = trade[0]
                if START <= timestamp < END:
                    window = (timestamp - START) // STEP
                    rows[window] += 1
                    markets[window].add(cid)
                    times[window].append(timestamp)
        if oldest is not None and oldest < START + STEP and newest >= START + 2 * STEP:
            spans_gap += 1

    windows = [
        dict(
            start_utc=utc(START + i * STEP),
            end_exclusive_utc=utc(START + (i + 1) * STEP),
            rows=rows[i],
            markets=len(markets[i]),
            first_utc=utc(min(stamps)) if stamps else None,
            last_utc=utc(max(stamps)) if stamps else None,
        )
        for i, stamps in enumerate(times)
    ]
    return dict(
        archive_source=source,
        qualifying_archive_markets=len(cohort),
        qualifying_cids_sha256=digest(sorted(cohort)),
        matched_sealed_tapes=len(tapes),
        tape_roots_sha256=digest(tapes),
        tapes_spanning_gap=spans_gap,
        pages_verified=pages,
        tape_rows_verified=total,
        windows=windows,
    )


if __name__ == "__main__":
    with open_readonly() as connection:
        connection.execute("BEGIN")
        result = {
            category: compare(connection, category)
            for category in ("sports", "weather")
        }
    print(json.dumps(result, indent=2, sort_keys=True))
