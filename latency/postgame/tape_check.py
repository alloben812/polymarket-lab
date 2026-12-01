"""Check the first 50 sealed print messages against the same token's preceding public quotes."""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from latency.disk_policy import DATA_LIMIT, RECORDER_STOP
from .capture import ROOT, S, read_segment


def convention(trade, quote, both_sides=False):
    if quote is None:
        return "no_seed"
    bid, ask = quote["bid"], quote["ask"]
    if both_sides and (bid is None or ask is None):
        return "one_sided"
    if bid is not None and ask is not None and bid >= ask:
        return "locked_crossed"
    price = Decimal(trade["price"])
    side = trade.get("side")
    if side not in ("BUY", "SELL"):
        return "unknown_side"
    if bid is not None and price <= bid:
        return "taker" if side == "SELL" else "maker"
    if ask is not None and price >= ask:
        return "taker" if side == "BUY" else "maker"
    return (
        "inside_spread"
        if bid is not None and ask is not None
        else "missing_relevant_side"
    )


class Quotes:
    def __init__(self):
        self.books = {}
        self.history = defaultdict(list)
        self.cids = {}

    def gap(self, event):
        cid = event.get("condition_id")
        for tok in list(self.books):
            if cid is None or self.cids[tok] == cid:
                del self.books[tok]
                self.history.pop(tok, None)

    def update(self, e):
        tok = e["asset_id"]
        self.cids[tok] = e["condition_id"]
        if e["kind"] == "book":
            self.books[tok] = [
                {Decimal(p): Decimal(q) for p, q in e[k] if Decimal(q) > 0}
                for k in ("bids", "asks")
            ]
        elif tok not in self.books:
            return
        book = self.books[tok]
        if e["kind"] == "price_change":
            levels = book[0 if e["side"] == "BUY" else 1]
            p, q = Decimal(e["price"]), Decimal(e["size"])
            if q:
                levels[p] = q
            else:
                levels.pop(p, None)
        # Use the direct BBO carried by a level update when available. Missing
        # side sentinels represent absence, not executable prices at 0 or 1.
        bid = (
            Decimal(e["best_bid"])
            if e.get("best_bid") is not None
            else max(book[0], default=None)
        )
        ask = (
            Decimal(e["best_ask"])
            if e.get("best_ask") is not None
            else min(book[1], default=None)
        )
        self.history[tok].append(
            dict(
                recv=e["recv_ns"],
                venue=e.get("venue_ms"),
                bid=bid if bid else None,
                ask=ask if ask != 1 else None,
                kind=e["kind"],
            )
        )

    def compare(self, e):
        hist = self.history.get(e["asset_id"], [])
        t = e["recv_ns"]
        v = e.get("venue_ms")
        # Equal local times are excluded, including updates in this print's own WS frame.
        before = bisect_left(hist, t, key=lambda q: q["recv"])
        usable = hist[:before]
        latest = usable[-1] if usable else None
        strict = next(
            (
                q
                for q in reversed(usable)
                if q["venue"] is not None and v is not None and q["venue"] < v
            ),
            None,
        )
        cutoff = bisect_left(hist, t - S + 1, key=lambda q: q["recv"])
        second = hist[cutoff - 1] if cutoff else None
        return latest, strict, second, len(hist) - before


def quote_doc(q):
    if not q:
        return None
    return dict(
        received_ns=q["recv"],
        venue_ms=q["venue"],
        kind=q["kind"],
        bid=str(q["bid"]) if q["bid"] is not None else None,
        ask=str(q["ask"]) if q["ask"] is not None else None,
    )


def disk_scenarios(files, activity, database, cutoff):
    """Use allocated blocks of the original files and timestamped disk observations."""
    started = files[0]["first_ns"]
    ns = cutoff - started
    total = sum(f["allocated_bytes"] for f in files)
    logical = sum(f["logical_bytes"] for f in files)
    # The first tape with books includes the universe and the initial book burst.
    steady = files[activity + 1 :]
    steady_ns = cutoff - steady[0]["first_ns"] if steady else 0
    steady_bytes = sum(f["allocated_bytes"] for f in steady)
    week = 7 * 86400 * S
    output = dict(
        start_ns=started,
        through_ns=cutoff,
        seconds=ns / S,
        allocated_bytes=total,
        logical_bytes=logical,
        week_at_full_sample_rate_bytes=round(total * week / ns) if ns > 0 else None,
        steady_seconds=steady_ns / S,
        steady_allocated_bytes=steady_bytes,
        week_at_post_startup_rate_bytes=round(steady_bytes * week / steady_ns)
        if steady_ns > 0
        else None,
    )
    if not database.is_file():
        return output
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        latest = db.execute(
            "SELECT ns,allocated,free FROM observations WHERE ns<=? ORDER BY ns DESC LIMIT 1",
            (cutoff,),
        ).fetchone()
        if latest:
            base = db.execute(
                "SELECT ns,allocated FROM observations WHERE ns<=? ORDER BY ns DESC LIMIT 1",
                (latest[0] - 3600 * S,),
            ).fetchone()
    if not latest:
        return output
    output.update(
        shared_sample_ns=latest[0],
        shared_allocated_bytes=latest[1],
        filesystem_free_bytes=latest[2],
        hard_limit_bytes=DATA_LIMIT,
        recorder_stop_bytes=RECORDER_STOP,
        shared_headroom_before_stop_bytes=RECORDER_STOP - latest[1],
    )
    if base:
        elapsed = latest[0] - base[0]
        change = latest[1] - base[1]
        output.update(
            shared_baseline_ns=base[0],
            shared_baseline_bytes=base[1],
            shared_elapsed_seconds=elapsed / S,
            shared_growth_bytes=change,
            week_at_recent_shared_net_rate_bytes=round(change * week / elapsed),
            hours_until_guard_at_shared_rate=(RECORDER_STOP - latest[1])
            * elapsed
            / change
            / S
            / 3600
            if change > 0
            else None,
        )
    return output


def check(root=ROOT, limit=50):
    if limit < 1:
        raise ValueError("positive sample size required")
    q = Quotes()
    records = []
    files = []
    reports = defaultdict(Counter)
    first_book = None
    for f in sorted((root / "segments").glob("*.jsonl.zst")):
        end = None
        for i, e in enumerate(read_segment(f)):
            end = e["recv_ns"]
            if len(records) == limit:
                continue
            k = e["kind"]
            if k == "gap":
                q.gap(e)
            elif k in ("book", "price_change", "best_bid_ask"):
                if k == "book" and first_book is None:
                    first_book = len(files)
                q.update(e)
            elif k == "last_trade_price":
                latest, strict, second, ties = q.compare(e)
                states = {}
                for label, book in zip(
                    ("before_receipt", "strictly_earlier_venue", "one_second_before"),
                    (latest, strict, second),
                ):
                    state = convention(e, book)
                    states[label] = state
                    reports[label][state] += 1
                reports["two_sided_before_receipt"][
                    convention(e, latest, both_sides=True)
                ] += 1
                same_or_newer = (
                    latest is not None
                    and latest["venue"] is not None
                    and e.get("venue_ms") is not None
                    and latest["venue"] >= e["venue_ms"]
                )
                changed = bool(
                    latest
                    and second
                    and (latest["bid"], latest["ask"]) != (second["bid"], second["ask"])
                )
                records.append(
                    dict(
                        file=f.name,
                        row=i,
                        cid=e["condition_id"],
                        token=e["asset_id"],
                        side=e.get("side"),
                        price=e["price"],
                        size=e.get("size"),
                        recv_ns=e["recv_ns"],
                        venue_ms=e.get("venue_ms"),
                        transaction_hash=e.get("transaction_hash"),
                        trade_id=e.get("trade_id"),
                        states=states,
                        before=quote_doc(latest),
                        strict_venue=quote_doc(strict),
                        one_second_before=quote_doc(second),
                        quote_at_or_after_trade_venue_time=same_or_newer,
                        prior_bbo_changed_in_last_second=changed,
                        excluded_equal_receipt_updates=ties,
                    )
                )
        if end is None:
            raise ValueError("empty sealed segment")
        s = f.stat()
        files.append(
            dict(
                file=f.name,
                sha256=sha256(f.read_bytes()).hexdigest(),
                first_ns=int(f.name.split(".")[0]),
                last_ns=end,
                logical_bytes=s.st_size,
                allocated_bytes=s.st_blocks * 512,
            )
        )
        if len(records) == limit:
            break
    if not records or first_book is None:
        raise ValueError("no usable sealed sample")
    stats = {}
    for k, x in reports.items():
        decided = x["taker"] + x["maker"]
        stats[k] = dict(
            counts=dict(x),
            directional=decided,
            directional_fraction=decided / len(records),
            taker_fraction_of_directional=x["taker"] / decided if decided else None,
        )
    return dict(
        requested=limit,
        observed=len(records),
        complete=len(records) == limit,
        first_print_utc=datetime.fromtimestamp(
            records[0]["recv_ns"] / S, UTC
        ).isoformat(),
        last_print_utc=datetime.fromtimestamp(
            records[-1]["recv_ns"] / S, UTC
        ).isoformat(),
        reported_sides=dict(Counter(x["side"] for x in records)),
        per_reported_side={
            side: dict(
                Counter(
                    r["states"]["before_receipt"] for r in records if r["side"] == side
                )
            )
            for side in ("BUY", "SELL")
        },
        lag_sensitivity_cross_table=dict(
            Counter(
                r["states"]["before_receipt"] + "/" + r["states"]["one_second_before"]
                for r in records
            )
        ),
        distinct_tokens=len({r["token"] for r in records}),
        unique_transactions=len(
            {x["transaction_hash"] for x in records if x["transaction_hash"]}
        ),
        venue_equal_or_later_in_preceding_quote=sum(
            r["quote_at_or_after_trade_venue_time"] for r in records
        ),
        changed_bbo_in_preceding_second=sum(
            r["prior_bbo_changed_in_last_second"] for r in records
        ),
        equal_receipt_updates_excluded=sum(
            r["excluded_equal_receipt_updates"] for r in records
        ),
        convention=stats,
        segments=files,
        disk=disk_scenarios(
            files,
            first_book,
            root.parent / "disk-observations.sqlite",
            files[-1]["last_ns"],
        ),
        rows=records,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--rows",
        action="store_true",
        help="include the audit rows with exact clocks and tape references",
    )
    args = ap.parse_args()
    report = check()
    if not args.rows:
        report.pop("rows")
    print(json.dumps(report, indent=2))
