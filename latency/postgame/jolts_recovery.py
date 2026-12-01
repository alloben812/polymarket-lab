"""Reconstruct the December 1 JOLTS restart and the preceding transport interruptions."""

from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from .capture import ROOT, read_segment
from .engine import encoded
from .first_fill import utc
from .gaps_1151 import report


FIRST = "01796135940154032000.jsonl.zst"
PREVIOUS_CONNECTION = "01796136462815274000.jsonl.zst"
PAUSE = "01796136510001773000.jsonl.zst"
CATALOG = "01796136706090173000.jsonl.zst"
RESUMED = "01796137801676270000.jsonl.zst"
FOLLOWUP = "01796138190002374000.jsonl.zst"
END = 1796137920000000000  # Exclusive, 15:12 UTC.


def connection_books(paths):
    subscribed = set()
    first_books = {}
    seen_assets = set()
    batches = []
    for path in paths:
        for row in read_segment(path):
            if row["kind"] == "subscription":
                batches.append(
                    dict(
                        time=utc(row["recv_ns"]),
                        operation=row["operation"],
                        assets=len(row["assets"]),
                    )
                )
                if row["operation"] == "subscribe":
                    subscribed.update(row["assets"])
                elif row["operation"] == "unsubscribe":
                    subscribed.difference_update(row["assets"])
                else:
                    raise ValueError("unknown subscription operation")
            if row["kind"] == "book":
                first_books.setdefault(
                    row["asset_id"], (row["recv_ns"], row["venue_ms"])
                )
            if row.get("asset_id"):
                seen_assets.add(row["asset_id"])
    return subscribed, first_books, seen_assets, batches


def receipt():
    result = report(
        first=FIRST, last=RESUMED, end=END, expected_windows=4, metadata_rows=(335,)
    )
    directory = ROOT / "segments"
    before, old_books, _, _ = connection_books(
        p
        for p in sorted(directory.glob("*.jsonl.zst"))
        if PREVIOUS_CONNECTION <= p.name <= PAUSE
    )
    after, books, seen, batches = connection_books([directory / RESUMED])
    catalog = {
        r["condition_id"]: r
        for r in read_segment(directory / CATALOG)
        if r["kind"] == "market"
    }
    by_token = {t: cid for cid, m in catalog.items() for t in m["tokens"]}
    missing = after - books.keys()
    markets = Counter(by_token[t] for t in after)
    missing_markets = Counter(by_token[t] for t in missing)
    if any(n != 2 for n in (*markets.values(), *missing_markets.values())):
        raise ValueError("incomplete token pair in subscription or missing set")
    venue_stamps = [utc(v * 10**6) for _, v in books.values()]
    result["first_resumed_segment"] = dict(
        segment=RESUMED,
        previous_connection_subscriptions=len(before),
        previous_connection_with_books=len(before & old_books.keys()),
        subscriptions=len(after),
        markets=len(markets),
        assets_with_books=len(after & books.keys()),
        markets_with_two_books=len(markets) - len(missing_markets),
        subscription_batches=batches,
        last_first_book=utc(max(t for t, _ in books.values())),
        first_books_venue_time_range=[min(venue_stamps), max(venue_stamps)],
        first_books_by_venue_utc_date=Counter(t[:10] for t in venue_stamps),
        missing_assets_with_any_addressed_row=len(missing & seen),
        missing_assets_with_pre_pause_books=len(missing & old_books.keys()),
        missing_markets=[
            {
                k: catalog[cid][k]
                for k in ("condition_id", "slug", "sport", "active", "closed")
            }
            for cid in sorted(missing_markets)
        ],
    )
    closed = {
        row["condition_id"]: row
        for row in read_segment(directory / FOLLOWUP)
        if row["kind"] == "settlement" and row["condition_id"] in missing_markets
    }
    if closed.keys() != missing_markets.keys() or not all(
        r["winner_token"] for r in closed.values()
    ):
        raise ValueError("incomplete follow-up on unseeded pairs")
    result["files_sha256"][FOLLOWUP] = sha256(
        (directory / FOLLOWUP).read_bytes()
    ).hexdigest()
    result["followup_on_unseeded_markets"] = dict(
        segment=FOLLOWUP,
        official_outcomes=len(closed),
        first_recorded=utc(min(r["recv_ns"] for r in closed.values())),
        last_recorded=utc(max(r["recv_ns"] for r in closed.values())),
    )
    with closing(
        sqlite3.connect(
            f"{(ROOT / 'paper.sqlite').resolve().as_uri()}?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        (digest, through) = db.execute(
            "select sha,through from segments where id=?", (RESUMED,)
        ).fetchone()
        ledger_digest = sha256(b"[[")
        for i, row in enumerate(read_segment(directory / RESUMED)):
            if i:
                ledger_digest.update(b",")
            ledger_digest.update(encoded(row).encode())
        ledger_digest.update(b"],null]")
        if digest != ledger_digest.hexdigest():
            raise ValueError("paper consumer event digest differs from sealed events")
        result["paper_applied_resumed_segment"] = dict(
            through=utc(through), canonical_event_sha256=digest
        )
        settlements = [
            (cid, json.loads(body))
            for cid, body in db.execute(
                "select cid,body from audit where kind='settled' and segment=? order by seq",
                (FOLLOWUP,),
            )
            if cid in closed
        ]
        result["followup_on_unseeded_markets"].update(
            markets_with_paper_settlements=len({cid for cid, _ in settlements}),
            scenario_settlements=len(settlements),
            with_uncertain_execution=sum(body["uncertain"] for _, body in settlements),
            with_confirmed_shares=sum(
                Decimal(body["known_shares"]) > 0 for _, body in settlements
            ),
        )
    return result


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False))
