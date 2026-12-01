"""Verify the first postgame paper fills against immutable wire rows and cutoff-bounded SQLite events."""

import argparse
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .capture import read_segment
from .engine import CELLS
from .service import ROOT

D = Decimal
FIRST_END = 1796107200000000000  # 06:40 UTC exclusive.
NEXT_END = FIRST_END + 120_000_000_000
PRIMARY = "1000|0.995|conservative"
# Sealed Gamma market observations used for identifying the named sides.
METADATA = {
    "0x7980b7344972401acd20bcb63122183b48d0128b03d4e65725c4b714a20a1c03": (
        "01796106840000608000.jsonl.zst",
        4994,
    ),
    "0xc2beda833be0466b263cb5c4875385674216af7753073fe1d1f7b2bdca15fc04": (
        "01796105850013653000.jsonl.zst",
        4186,
    ),
}


def utc(ns):
    return (
        datetime.fromtimestamp(ns // 1_000_000_000, UTC).strftime("%Y-%m-%dT%H:%M:%S")
        + f".{ns % 1_000_000_000:09d}Z"
    )


def audit_rows(db, cid, stop):
    sql = "SELECT at_ns,kind,cell,segment,body FROM audit WHERE cid=? AND at_ns<? ORDER BY at_ns,seq"
    return [
        dict(at=t, kind=k, cell=c, segment=s, body=json.loads(b))
        for t, k, c, s, b in db.execute(sql, (cid, stop))
    ]


def read_evidence(root, pointers):
    by_seg = {}
    for seg, i in pointers:
        by_seg.setdefault(seg, set()).add(i)
    found = {}
    digests = {}
    for seg, indexes in by_seg.items():
        path = root / "segments" / seg
        # Exhaust the iterator to verify the recorder's frame digest and footer.
        for i, row in enumerate(read_segment(path)):
            if i in indexes:
                found[(seg, i)] = row
        digests[seg] = sha256(path.read_bytes()).hexdigest()
    if set(found) != set(pointers):
        raise ValueError("missing source row")
    return found, digests


def replay(root=ROOT):
    uri = (root / "paper.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("SELECT max(through) FROM segments").fetchone()[0] < NEXT_END:
            raise ValueError("the as-of window has not closed")
        bounds = []
        for stop in (FIRST_END, NEXT_END):
            seen = {}
            for t, cid, cell, body in db.execute(
                "SELECT at_ns,cid,cell,body FROM audit WHERE kind='eligible_print' AND at_ns<? ORDER BY at_ns,seq",
                (stop,),
            ):
                if D(json.loads(body)["fill"]) > 0:
                    seen.setdefault(cid, {"first_ns": t, "cells": set()})["cells"].add(
                        cell
                    )
            bounds.append(seen)
        if len(bounds[0]) != 1 or len(bounds[1]) != 2:
            raise ValueError("unexpected historical event count at the two cutoffs")
        cid = next(iter(bounds[0]))
        other = next(c for c in bounds[1] if c != cid)
        first = audit_rows(db, cid, FIRST_END)
        following = audit_rows(db, other, NEXT_END)
        # Resolution, official close or a correction in either interval would change risk accounting.
        accounting_flags = {
            "settled",
            "settlement_revoked",
            "late_official_close",
            "market_closed",
            "outcome_conflict",
            "gap",
            "censored",
        }
        for rows in (first, following):
            if any(r["kind"] in accounting_flags for r in rows):
                raise ValueError(
                    "inspect the changed or unresolved historical accounting state"
                )
        if any(r["kind"] == "settled" for r in audit_rows(db, cid, NEXT_END)):
            raise ValueError("first position settled by the follow-up boundary")
    (signal,) = [r for r in first if r["kind"] == "signal"]
    proposals = {r["cell"]: r for r in first if r["kind"] == "placed"}
    if set(proposals) != set(CELLS):
        raise ValueError("missing alternative paper placement")
    main = proposals[PRIMARY]
    book_key = tuple(main["body"]["source"])
    rawprints = [
        r for r in first if r["kind"] == "eligible_print" and r["cell"] == PRIMARY
    ]
    (later,) = [
        r for r in following if r["kind"] == "eligible_print" and r["cell"] == PRIMARY
    ]
    keys = [
        *METADATA.values(),
        book_key,
        *[(r["segment"], r["body"]["row"]) for r in [*rawprints, later]],
    ]
    evidence, digests = read_evidence(root, keys)

    def market(sid, asset, at):
        seg, idx = METADATA[sid]
        m = evidence[(seg, idx)]
        if (
            m["kind"] != "market"
            or m["condition_id"] != sid
            or m["recv_ns"] >= at
            or m.get("winner_token")
            or m.get("closed")
            or asset not in m["tokens"]
        ):
            raise ValueError("the historical market identity disagrees")
        return dict(
            condition_id=sid,
            slug=m["slug"],
            outcomes=m["outcomes"],
            purchased_token=asset,
            purchased_outcome=m["outcomes"][m["tokens"].index(asset)],
            metadata_utc=utc(m["recv_ns"]),
            metadata_segment=seg,
            metadata_row=idx,
        )

    def print_evidence(sid, r):
        b = r["body"]
        seg = r["segment"]
        idx = b["row"]
        w = evidence[(seg, idx)]
        if (
            w["kind"] != "last_trade_price"
            or w["condition_id"] != sid
            or w["asset_id"] != b["token"]
            or w["recv_ns"] != r["at"]
            or w["venue_ms"] != b["venue_ms"]
            or w["side"] != b["side"]
            or D(w["price"]) * 10000 != b["level"]
            or D(w["size"]) != D(b["volume"])
        ):
            raise ValueError("the eligible print differs from its wire message")
        return dict(
            segment=seg,
            row=idx,
            transaction_hash=w["transaction_hash"],
            token=w["asset_id"],
            venue_utc=utc(w["venue_ms"] * 1_000_000),
            received_utc=utc(w["recv_ns"]),
            side=w["side"],
            price=w["price"],
            size=w["size"],
            paper_fill_shares=b["fill"],
        )

    book = evidence[book_key]
    token = signal["body"]["side"]
    if (
        main["body"]["side"] != token
        or book.get("condition_id") != cid
        or book.get("asset_id") != token
        or book["recv_ns"] != main["body"]["last_book_ns"]
        or signal["at"] + 1_000_000_000 != main["at"]
    ):
        raise ValueError("the public book does not match placement")
    market_main = market(cid, token, signal["at"])
    quotes = []
    cells = {}
    for cell, r in proposals.items():
        pos = r["body"]
        capacity = D(pos["shares"])
        acc = D(0)
        events = []
        for e in [
            i for i in first if i["kind"] == "eligible_print" and i["cell"] == cell
        ]:
            b = e["body"]
            eligible = max(D(0), D(b["volume"]) - D(b["ahead_before"]))
            added = min(capacity - acc, eligible)
            if added != D(b["fill"]):
                raise ValueError(
                    "displayed queue and volume disagree with the paper fill"
                )
            acc += added
            events.append(
                dict(wire_row=b["row"], queue_before=b["ahead_before"], fill=b["fill"])
            )
        cells[cell] = dict(
            order_shares=pos["shares"],
            limit=pos["price"],
            initial_queue=pos["ahead"],
            eligible_prints=events,
            filled_shares=str(acc),
            open_cost_usd=str(acc * D(pos["price"])),
        )
    for r in rawprints:
        quotes.append(print_evidence(cid, r))
    qty = D(cells[PRIMARY]["filled_shares"])
    limit = D(cells[PRIMARY]["limit"])
    later_print = print_evidence(other, later)
    return dict(
        first_cutoff_exclusive_utc=utc(FIRST_END),
        primary_market=market_main,
        signal_utc=utc(signal["at"]),
        placement_utc=utc(main["at"]),
        signal_alive=signal["body"]["alive"],
        placement_source=dict(
            segment=book_key[0],
            row=book_key[1],
            received_utc=utc(book["recv_ns"]),
            venue_utc=utc(book["venue_ms"] * 1_000_000),
            best_public_bid=str(D(main["body"]["bid"]) / 10000),
            displayed_bid_levels=[
                [str(D(p) / 10000), s] for p, s in main["body"]["bids_top"]
            ],
        ),
        first_fill_delay_seconds=str(
            D(rawprints[0]["at"] - main["at"]) / 1_000_000_000
        ),
        prints=quotes,
        cells=cells,
        settled_at_cutoff=False,
        observed_settlement_pnl_usd=None,
        conditional_per_filled_scenario=dict(
            filled_shares=str(qty),
            cost_usd=str(qty * limit),
            if_winner_net_usd=str(qty * (1 - limit)),
            if_loser_net_usd=str(-qty * limit),
        ),
        followup=dict(
            cutoff_exclusive_utc=utc(NEXT_END),
            second_market=market(other, later_print["token"], later["at"]),
            public_print=later_print,
            distinct_filled_markets_per_scenario={
                c: sum(c in x["cells"] for x in bounds[1].values()) for c in CELLS
            },
            observed_settlement_pnl_usd=None,
        ),
        sealed_file_sha256=digests,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    print(json.dumps(replay(args.root), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
