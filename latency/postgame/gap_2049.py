"""Replay the shared 20:49 UTC interruption and isolate uncertainty on paper orders."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
import sqlite3

from latency.dated_records.recorder import entries
from latency.dated_records.spotify_gap_0832 import (
    CATALOG,
    HOME,
    TWO_DAYS,
    audit_session,
)
from .capture import ROOT, read_segment
from .first_fill import utc
from .gaps_1151 import wire_windows
from .jolts_recovery import connection_books

GAP = "01796158170034084000"
RESUME = "01796158211916878000"
WITHDRAW = "01796158320021057000"
DATED_GAP = "01796157900015894000"
DATED_RESUME = "01796158197092191000"
DATED_STOP = 1796159100025216000
PAPER_STOP = 1796159220000000000  # 21:07 UTC exclusive.


def paper_ledger(gap_ns):
    with closing(
        sqlite3.connect(
            (ROOT / "paper.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("begin")
        assert (
            db.execute("select max(through) from segments").fetchone()[0] >= PAPER_STOP
        )
        prior = {
            c
            for (c,) in db.execute(
                "select distinct cid from audit where kind='censored' and at_ns<?",
                (gap_ns,),
            )
        }
        current = set()
        partial = set()
        cells = defaultdict(
            lambda: dict(affected=0, partially_filled=0, extra_cost_upper=D(0))
        )
        proof = sha256()
        sql = """select a.cid,a.cell,a.body,p.body from audit a join audit p
                 on p.cid=a.cid and p.cell=a.cell and p.kind='placed' and p.at_ns<a.at_ns
                 where a.kind='censored' and a.at_ns=? order by a.cid,a.cell"""
        for cid, cell, raw, placed in db.execute(sql, (gap_ns,)):
            proof.update(json.dumps([cid, cell, raw, placed]).encode() + b"\n")
            current.add(cid)
            order = json.loads(placed)
            known = D(json.loads(raw)["known_filled"])
            assert 0 <= known <= D(order["shares"])
            if known:
                partial.add(cid)
            s = cells[cell]
            s["affected"] += 1
            s["partially_filled"] += int(known > 0)
            s["extra_cost_upper"] += (D(order["shares"]) - known) * D(order["price"])
        settled = db.execute(
            """select count(*),count(distinct s.cid),
                sum(s.body->>'$.winner' = p.body->>'$.side'),sum(cast(s.body->>'$.known_shares' as real)>0)
                from audit s join audit x on x.cid=s.cid and x.cell=s.cell and x.kind='censored' and x.at_ns=?
                join audit p on s.cid=p.cid and s.cell=p.cell and p.kind='placed'
                where s.kind='settled' and s.at_ns<?""",
            (gap_ns, PAPER_STOP),
        ).fetchone()
        controls = dict(
            db.execute(
                "select kind,count(*) from audit where at_ns=? group by kind", (gap_ns,)
            )
        )
        fully = db.execute(
            "select count(*),count(distinct cid) from audit where at_ns=? and kind='order_end' "
            "and body->>'$.reason'='fully_filled_before_gap'",
            (gap_ns,),
        ).fetchone()
        assert sum(s["affected"] for s in cells.values()) == controls["censored"]
        actions = list(
            db.execute(
                """select kind,cid,cell,at_ns,segment,body from audit where at_ns>=? and at_ns<?
            and ((kind='eligible_print' and cast(body->>'$.fill' as real)>0) or
                 (kind='settled' and cast(body->>'$.known_shares' as real)>0)) order by seq""",
                (gap_ns, PAPER_STOP),
            )
        )
    for s in cells.values():
        s["extra_cost_upper"] = str(s["extra_cost_upper"])
    payments = []
    for kind, cid, cell, ns, seg, raw in actions:
        body = json.loads(raw)
        payments.append(
            [kind, cid, cell, utc(ns), body.get("fill", body.get("known_pnl")), seg]
        )
    return dict(
        prior_markets=len(prior),
        this_gap=len(current),
        shared=len(prior & current),
        distinct_since_launch=len(prior | current),
        paper_controls=controls,
        fully_filled_orders_and_markets=fully,
        partial_markets=sorted(partial),
        scenarios=dict(sorted(cells.items())),
        positions_sha256=proof.hexdigest(),
        censored_settled_orders_markets_winning_known_positive=settled,
        later_positive_fills_in_shares_and_settlements_in_usd=payments,
    )


def receipt():
    rawfiles = sorted(
        p
        for p in (ROOT / "segments").glob("*.jsonl.zst")
        if GAP <= p.name.split(".")[0] <= WITHDRAW
    )
    windows, reconnect = wire_windows(rawfiles[:2], expected_windows=1)
    gap = next(
        r
        for r in read_segment(rawfiles[0])
        if r["kind"] == "gap" and not r.get("condition_id")
    )
    assert rawfiles[1].name.startswith(RESUME)
    subscribed, books, _, _ = connection_books(rawfiles[1:2])
    missing = subscribed - books.keys()
    found = {}
    removed = set()
    for path in rawfiles[2:]:
        for r in read_segment(path):
            if r["kind"] == "book" and r["asset_id"] in missing:
                raise ValueError("missing asset reseeded before catalog withdrawal")
            if (
                r["kind"] == "market"
                and r.get("closed")
                and missing.intersection(r["tokens"])
            ):
                found[r["slug"]] = [
                    r["closed_ms"],
                    r["source_received_ms"],
                    r["condition_id"],
                ]
            if (
                r["kind"] == "subscription"
                and r["operation"] == "unsubscribe"
                and missing.intersection(r["assets"])
            ):
                removed.update(missing.intersection(r["assets"]))
                withdrawn_at = r["recv_ns"]
    assert missing == removed and 2 * len(found) == len(missing)
    dated = sorted(
        p
        for p in (HOME / "segments").glob("*.jsonl.zst")
        if int(DATED_RESUME) <= int(p.name.split(".")[0]) < DATED_STOP
    )
    prior = HOME / "segments" / (DATED_GAP + ".jsonl.zst")
    end = next(r for k, _, _, r in entries(prior) if k == "end")
    assert end["reason"] == "stream_receipt_clock_or_silence"
    roster = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
        if m["family"] == "spotify_wrapped"
    }
    current = audit_session([p.name.split(".")[0] for p in dated], roster)
    assert current.confirmed == DATED_STOP
    valid = {
        c: max(t, current.first_no[c])
        for c, t in current.known_since.items()
        if c in current.first_no
    }
    return dict(
        paper_cutoff_exclusive=utc(PAPER_STOP),
        wire=windows[0],
        gap_paper_at=utc(gap["since_ns"]),
        initial_subscription=len(subscribed),
        initial_direct_books=len(books),
        last_initial_book=utc(max(t for t, _ in books.values())),
        withdrawn_utc=utc(withdrawn_at),
        closed_without_reseed=found,
        dated_last_received=utc(end["confirmed_ns"]),
        dated_first_received=utc(current.first_wire),
        dated_gap_ns=current.first_wire - end["confirmed_ns"],
        overlap_ns=min(reconnect, current.first_wire)
        - max(gap["since_ns"], end["confirmed_ns"]),
        dated_cutoff=utc(current.confirmed),
        spotify_valid_pairs=Counter(roster[c]["role"] for c in valid),
        spotify_earliest_possible_48h=utc(min(valid.values()) + TWO_DAYS),
        inputs_sha256={
            p.name: sha256(p.read_bytes()).hexdigest()
            for p in [*rawfiles, prior, *dated, CATALOG]
        },
        ledger=paper_ledger(gap["since_ns"]),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, sort_keys=True))
