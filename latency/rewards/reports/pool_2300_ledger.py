"""Reconcile the December 2 closing hour, the midnight selection and its public feed."""

from collections import Counter
from contextlib import closing
import csv
import hashlib
import json
import sys

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.hourly_pool_share import iso
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_receipt import HOME, account_home, unpack

START = 29937540
END = START + 60


def published(feed):
    report = feed["reward_pool_share_hourly"]
    assert report["cohort_count"] == 855 and report["as_of_utc"] == iso(END)
    with (HOME.parent / "hourly_pool_share/hourly.csv").open(newline="") as f:
        rows = [
            r
            for r in csv.DictReader(f)
            if iso(END - 48 * 60) <= r["hour_utc"] < iso(END)
        ]
    assert len(report["rows"]) == len(rows) == 96
    for public, row in zip(report["rows"], rows, strict=True):
        assert len(public) == 15 and public["window_state"] == "full_hour"
        for key, value in public.items():
            if isinstance(value, (int, float)):
                assert float(row[key]) == value
            elif value is None:
                assert row[key] == ""
            else:
                assert row[key] == value
    candidates = feed["reward_candidates"]
    return dict(
        rows=len(rows),
        fields=len(rows[0]),
        public_fields=len(report["rows"][0]),
        generated=feed["generated_utc"],
        cohort_sha=report["cohort_sha256"],
        candidates={
            k: candidates[k]
            for k in (
                "snapshot_minute_utc",
                "listed_markets",
                "rankable_markets",
                "rankable_open_markets",
                "listing_complete",
                "books_complete",
                "listing_clean",
            )
        },
        rows_sha256=hashlib.sha256(
            json.dumps(report["rows"], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )


def records(db, start, end):
    return db.execute(
        "SELECT minute,payload,records,audit FROM decisions JOIN accounted USING(minute) "
        "WHERE minute BETWEEN ? AND ? ORDER BY minute",
        (start, end),
    ).fetchall()


def ledger():
    tape_counts = Counter()
    for tick in range(START, END):
        tape = print_receipt(HOME.parent, tick)
        assert (
            tape["complete"]
            and tape["bracket_older_s"]
            < tick * 60
            < (tick + 1) * 60
            <= tape["bracket_latest_s"]
        )
        tape_counts.update(
            identified=sum(tape["counts"].values()),
            unidentified=tape["unresolved_other_rows"],
            detailed=len(tape["rewarded_prints"]),
            supplementary=tape.get("paper_pair_prints", 0),
        )
    all_watched, roster, account = set(), {}, {}
    for name in "ABV":
        with closing(read_only(account_home(HOME, name) / "paper.sqlite")) as db:
            data = records(db, START, END)
        assert len(data) == 61
        marks = {}
        executions = []
        watched = set()
        for t, payload, stored, audited in data:
            decision, events, audit = map(unpack, (payload, stored, audited))
            assert audit["public_prints_available"]
            if t < END:
                watched.update(
                    (e["cid"], e["trade_id"])
                    for e in audit["inputs"]
                    if e["kind"] == "trade"
                )
            if t in (START, END):
                roster[name, t] = set(decision["roster"])
            if t == END:
                valued = [m for m in decision["rows"] if m["mid"] is not None]
                boundary = dict(
                    source=iso(decision["source_minute"]),
                    selected=len(decision["roster"]),
                    priced=len(valued),
                    eligible=sum(m["eligible"] for m in valued),
                    ages_ms=sorted(t * 60_000 - m["book_ms"] for m in valued),
                )
                midnight = {
                    m: dict(free=s["free_usd"], locked=s["locked_usd"])
                    for m, s in audit["summary"].items()
                }
            for e in events:
                label = (e["model"], "hour" if t < END else "midnight")
                g = marks.setdefault(
                    label,
                    dict(
                        kinds=Counter(),
                        quotes={},
                        samples=Counter(),
                        reward_usd=0,
                        settlement_pnl_usd=0,
                    ),
                )
                g["kinds"][e["kind"]] += 1
                if e["kind"] == "sample":
                    g["samples"][e["status"]] += 1
                    if e["reward_usd"] is not None:
                        g["reward_usd"] += e["reward_usd"]
                if e["kind"] == "fill":
                    (public,) = [
                        r
                        for r in audit["inputs"]
                        if r["kind"] == "trade" and r["trade_id"] == e["trade_id"]
                    ]
                    (market,) = [r for r in decision["rows"] if r["cid"] == e["cid"]]
                    assert (
                        public["cid"] == e["cid"] and public["size"] == e["print_size"]
                    )
                    expected = (
                        public["venue_ms"] // 1000,
                        market["tokens"][public["outcome"]],
                        public["side"],
                        public["price"],
                        public["size"],
                    )
                    receipt = print_receipt(HOME.parent, t)
                    assert any(
                        (s, token, side, float(price), float(size)) == expected
                        for s, c, token, side, price, size in receipt["rewarded_prints"]
                        if c == e["cid"]
                    )
                    executions.append(dict(fill=e, public=public, slug=market["slug"]))
                if e["kind"] == "settlement":
                    g["settlement_pnl_usd"] += e["pnl_usd"]
                if e["kind"] == "quote":
                    slug = next(
                        m["slug"] for m in decision["rows"] if m["cid"] == e["cid"]
                    )
                    q = g["quotes"].setdefault(
                        slug,
                        dict(
                            first=iso(t),
                            size=e["size"],
                            reserved_usd=e["reserved_usd"],
                            count=0,
                        ),
                    )
                    q.update(last=iso(t), count=q["count"] + 1)
            if t == END - 1:
                end_summary = {
                    m: {
                        k: s[k]
                        for k in (
                            "free_usd",
                            "reward_raw_usd",
                            "reward_credited_lower_bound_usd",
                            "reward_final_usd",
                            "fills",
                        )
                    }
                    for m, s in audit["summary"].items()
                }
                last_print_ms = audit["print_sealed_ms"]
        all_watched.update(watched)
        account[name] = dict(
            first=len(roster[name, START]),
            next=len(roster[name, END]),
            retained=len(roster[name, START] & roster[name, END]),
            watched_trades=len(watched),
            executions=executions,
            ledger={k + ":" + part: v for (k, part), v in marks.items()},
            summary_at_hour_end=end_summary,
            midnight=midnight,
            midnight_decision=boundary,
        )
    return dict(
        tape=tape_counts,
        distinct_watched=len(all_watched),
        accounts=account,
        distinct_rosters=[
            len(set.union(*(roster[n, t] for n in "ABV"))) for t in (START, END)
        ],
        last_print_sealed_ms=last_print_ms,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(
            json.dumps(
                dict(published=published(json.load(sys.stdin)), ledger=ledger()),
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
        )
