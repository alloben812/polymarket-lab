"""Reproduce the first non-startup feed interruption and its bounded paper impact."""

import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .capture import ROOT, WIRE, gap_audit, read_segment
from .engine import CELLS
from .first_fill import METADATA, PRIMARY, read_evidence, utc

D = Decimal
CUTOFF = 1796109900000000000  # 07:25 UTC exclusive
BROKEN = "01796109150000587000.jsonl.zst"
RESUMED = "01796109157029585000.jsonl.zst"


def evidence(root=ROOT):
    archive = root / "segments"
    frames = list(read_segment(archive / BROKEN))
    control_idx, control = next(
        (i, e)
        for i, e in enumerate(frames)
        if e["kind"] == "gap" and not e.get("condition_id")
    )
    wire = frames[control_idx - 1]
    since = control["since_ns"]
    if wire["kind"] not in WIRE or wire["recv_ns"] != since:
        raise ValueError(
            "control does not refer to the immediately preceding wire message"
        )
    resumed = list(read_segment(archive / RESUMED))
    cidx, c = next((i, e) for i, e in enumerate(resumed) if e["kind"] == "connected")
    didx, data = next(
        (i, e) for i, e in enumerate(resumed) if e["kind"] in WIRE - {"connected"}
    )
    if c["since_ns"] != since or c["until_ns"] != data["recv_ns"]:
        raise ValueError("reconnect boundaries differ from observed data")
    uri = (root / "paper.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("select max(through) from segments").fetchone()[0] < CUTOFF:
            raise ValueError("cutoff has not been fully processed")
        names = [
            archive / n
            for (n,) in db.execute(
                "select id from segments where through<? order by id", (CUTOFF,)
            )
        ]
        audit = gap_audit(names)
        at_gap = [
            (cid, kind, cell, json.loads(raw))
            for cid, kind, cell, raw in db.execute(
                "select cid,kind,cell,body from audit where at_ns=? and segment=?",
                (since, BROKEN),
            )
        ]
        effects = {
            cell: dict(
                censored=len(
                    {cid for cid, k, s, _ in at_gap if k == "censored" and s == cell}
                ),
                already_filled_closed=len(
                    {
                        cid
                        for cid, k, s, b in at_gap
                        if k == "order_end"
                        and s == cell
                        and b.get("reason") == "fully_filled_before_gap"
                    }
                ),
            )
            for cell in CELLS
        }
        positions = []
        for cid, meta_key in METADATA.items():
            events = [
                (at, kind, seg, json.loads(body))
                for at, kind, seg, body in db.execute(
                    "select at_ns,kind,segment,body from audit where cid=? and cell=? and at_ns<? order by seq",
                    (cid, PRIMARY, CUTOFF),
                )
            ]
            _, _, _, placed = next(e for e in events if e[1] == "placed")
            executed = [
                e
                for e in events
                if e[1] == "eligible_print" and e[0] < since and D(e[3]["fill"]) > 0
            ]
            pointers = [(seg, b["row"]) for _, _, seg, b in executed]
            actual, digests = read_evidence(root, [*pointers, meta_key])
            meta = actual[meta_key]
            token = placed["side"]
            out = meta["outcomes"][meta["tokens"].index(token)]
            if meta["condition_id"] != cid:
                raise ValueError("market metadata does not match")
            qty = D(0)
            fills = []
            for (at, _, seg, b), ptr in zip(executed, pointers):
                w = actual[ptr]
                if (
                    w["kind"] != "last_trade_price"
                    or w["recv_ns"] != at
                    or w["condition_id"] != cid
                    or w["asset_id"] != token
                    or w["side"] != "SELL"
                    or w["venue_ms"] != b["venue_ms"]
                    or D(w["price"]) * 10000 != b["level"]
                    or D(w["size"]) != D(b["volume"])
                    or D(b["fill"]) > D(w["size"])
                ):
                    raise ValueError("paper fill and underlying public trade disagree")
                qty += D(b["fill"])
                fills.append(
                    dict(
                        utc=utc(at),
                        market_sell_price=w["price"],
                        market_sell_shares=w["size"],
                        paper_shares=b["fill"],
                        segment=seg,
                        row=ptr[1],
                        tx=w["transaction_hash"],
                    )
                )
            (op,) = [
                (k, b)
                for market, k, s, b in at_gap
                if market == cid and s == PRIMARY and k in ("censored", "order_end")
            ]
            kind, body = op
            limit = D(placed["price"])
            size = D(placed["shares"])
            delta = size - qty
            if D(body.get("known_filled", body.get("filled"))) != qty:
                raise ValueError("gap event disagrees with prior fills")
            seeds = {}
            for i, e in enumerate(resumed):
                if e["kind"] == "book" and e.get("condition_id") == cid:
                    seeds.setdefault(
                        e["asset_id"], dict(row=i, received_utc=utc(e["recv_ns"]))
                    )
            if set(seeds) != set(meta["tokens"]):
                raise ValueError("both outcome books were not reseeded")
            possible = delta if kind == "censored" else D(0)
            settled = [b for at, k, seg, b in events if k == "settled"]
            if settled:
                raise ValueError("historical position settled before this cutoff")
            positions.append(
                dict(
                    cid=cid,
                    outcome=out,
                    paper_limit=str(limit),
                    placed_shares=str(size),
                    confirmed_before_gap_shares=str(qty),
                    known_open_cost_usd=str(qty * limit),
                    possible_extra_fill_shares=str(possible),
                    possible_extra_cost_usd=str(possible * limit),
                    gap_effect=kind,
                    gap_effect_reason=body["reason"],
                    unused_reserve_released_usd=body.get("released"),
                    officially_settled_at_cutoff=False,
                    confirmed_trade_rows=fills,
                    observed_reseeding=seeds,
                    fill_and_metadata_sha256=digests,
                )
            )
        fresh = list(
            db.execute(
                "select at_ns,cid,cell,body,segment from audit where kind=? and at_ns>? and at_ns<? order by seq",
                ("placed", c["until_ns"], CUTOFF),
            )
        )
        after = Counter(cell for _, _, cell, _, _ in fresh)
    return dict(
        as_of_exclusive_utc=utc(CUTOFF),
        full_segment_audit=audit,
        interruption=dict(
            last_wire_utc=utc(since),
            last_wire_kind=wire["kind"],
            last_wire_row=control_idx - 1,
            marked_utc=utc(control["recv_ns"]),
            detected_utc=utc(control["detected_ns"]),
            marked_row=control_idx,
            reason=control["reason"],
            connected_utc=utc(c["until_ns"]),
            connected_row=cidx,
            first_data_utc=utc(data["recv_ns"]),
            first_data_kind=data["kind"],
            first_data_row=didx,
            elapsed_seconds=str(D(c["until_ns"] - since) / 10**9),
            previous_archive=BROKEN,
            next_archive=RESUMED,
            archive_sha256={
                n: sha256((archive / n).read_bytes()).hexdigest()
                for n in (BROKEN, RESUMED)
            },
        ),
        affected_markets_receiving_gap=sum(k == "gap" for _, k, _, _ in at_gap),
        per_scenario_order_effects=effects,
        previous_known_filled_positions=positions,
        after_reconnect=dict(
            distinct_markets_with_new_placement=len({cid for _, cid, _, _, _ in fresh}),
            placements_per_scenario=dict(after),
            first_new_placement_utc=utc(fresh[0][0]) if fresh else None,
            first_new_placement_cid=fresh[0][1] if fresh else None,
            first_new_placement_segment=fresh[0][4] if fresh else None,
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    print(
        json.dumps(
            evidence(cli.parse_args().root),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )
