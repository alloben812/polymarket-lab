"""Replay the two December 1 late-morning wire interruptions through noon UTC."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from .capture import ROOT, WIRE, gap_audit, read_segment
from .engine import CELLS
from .first_fill import read_evidence, utc


END = 1796126400000000000
FIRST = "01796125860009898000.jsonl.zst"
LAST = "01796125988699431000.jsonl.zst"
CATALOG = "01796094840399520000.jsonl.zst"


def wire_windows(paths, expected_windows=2):
    last_wire = None
    last_connected_ns = None
    controls = []
    windows = []
    for path in paths:
        for i, row in enumerate(read_segment(path)):
            kind, stamp = row["kind"], row["recv_ns"]
            ref = dict(segment=path.name, row=i, kind=kind, received=utc(stamp))
            if kind == "gap" and not row.get("condition_id"):
                if last_wire is None or row["since_ns"] != last_wire[0]:
                    raise ValueError("gap marker disagrees with last durable wire row")
                controls.append(
                    dict(
                        **ref,
                        reason=row["reason"],
                        detected=utc(row["detected_ns"])
                        if "detected_ns" in row
                        else None,
                    )
                )
            elif kind == "connected" and controls:
                if row["since_ns"] != last_wire[0] or row["until_ns"] != stamp:
                    raise ValueError("reconnect disagrees with gap boundary")
                windows.append(
                    dict(
                        last_wire=last_wire[1],
                        controls=controls,
                        connected=ref,
                        elapsed_seconds=str(Decimal(stamp - last_wire[0]) / 10**9),
                    )
                )
                last_connected_ns = stamp
                controls = []
            elif kind in WIRE and windows and "first_data" not in windows[-1]:
                if (
                    kind != "book"
                    or ref["received"] != windows[-1]["connected"]["received"]
                ):
                    raise ValueError(
                        "first post-reconnect data is not a same-frame book"
                    )
                windows[-1]["first_data"] = ref
            if kind in WIRE:
                last_wire = stamp, ref
    if controls or len(windows) != expected_windows or "first_data" not in windows[-1]:
        raise ValueError("incomplete episode")
    return windows, last_connected_ns


def report(
    root=ROOT,
    *,
    first=FIRST,
    last=LAST,
    end=END,
    expected_windows=2,
    metadata_rows=(3, 180, 196),
):
    paths = [
        p
        for p in sorted((root / "segments").glob("*.jsonl.zst"))
        if first <= p.name <= last
    ]
    windows, resumed_ns = wire_windows(paths, expected_windows)
    audit = gap_audit(paths)
    segments = [control["segment"] for w in windows for control in w["controls"]]
    catalog, fingerprints = read_evidence(root, [(CATALOG, i) for i in metadata_rows])
    metadata = {m["condition_id"]: m for m in catalog.values()}
    fingerprints.update({p.name: sha256(p.read_bytes()).hexdigest() for p in paths})
    cells = {
        cell: dict(
            unknown_orders=0,
            max_extra_cost_usd=Decimal(0),
            already_filled_orders=0,
            later_placements=0,
            later_skips=Counter(),
        )
        for cell in CELLS
    }
    affected = set()
    confirmed = defaultdict(dict)
    per_control = []
    digest = sha256()
    uri = (root / "paper.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("begin")
        if db.execute("select max(through) from segments").fetchone()[0] < end:
            raise ValueError("paper cutoff is not indexed")
        for seg in segments:
            markets = set()
            newly_unknown = 0
            for cid, at, kind, cell, raw in db.execute(
                """select cid,at_ns,kind,cell,body from audit where segment=?
                   and kind in ('gap','censored','order_end') order by seq""",
                (seg,),
            ):
                body = json.loads(raw)
                if kind == "order_end" and body["reason"] != "fully_filled_before_gap":
                    continue
                digest.update(
                    json.dumps([seg, cid, at, kind, cell, raw]).encode() + b"\n"
                )
                if kind == "gap":
                    markets.add(cid)
                    continue
                (placed,) = db.execute(
                    "select body from audit where cid=? and cell=? and kind='placed' and at_ns<=?",
                    (cid, cell, at),
                ).fetchall()
                order = json.loads(placed[0])
                size, price = Decimal(order["shares"]), Decimal(order["price"])
                if kind == "censored":
                    if Decimal(body["known_filled"]) != 0:
                        raise ValueError("unexpected prior fill on uncertain order")
                    cells[cell]["unknown_orders"] += 1
                    newly_unknown += 1
                    cells[cell]["max_extra_cost_usd"] += size * price
                    affected.add(cid)
                else:
                    if size != Decimal(body["filled"]):
                        raise ValueError("order was not fully filled")
                    cells[cell]["already_filled_orders"] += 1
                    meta = metadata[cid]
                    confirmed[cid].update(
                        market=meta["slug"],
                        side=meta["outcomes"][meta["tokens"].index(order["side"])],
                    )
                    confirmed[cid].setdefault("shares_by_price", {})[order["price"]] = (
                        order["shares"]
                    )
                    confirmed[cid].setdefault("scenarios", []).append(cell)
            per_control.append(
                dict(
                    segment=seg,
                    markets_receiving_ledger_gap=len(markets),
                    newly_unknown_scenario_orders=newly_unknown,
                )
            )
        for cid, position in confirmed.items():
            position["official_paper_settlements_before_cutoff"] = db.execute(
                "select count(*) from audit where cid=? and kind='settled' and at_ns<?",
                (cid, end),
            ).fetchone()[0]
        for cell, kind, raw in db.execute(
            """select cell,kind,body from audit where at_ns>? and at_ns<?
               and kind in ('placed','not_placed') order by seq""",
            (resumed_ns, end),
        ):
            if kind == "placed":
                cells[cell]["later_placements"] += 1
            else:
                cells[cell]["later_skips"][json.loads(raw)["reason"]] += 1
    for cell in cells.values():
        cell["max_extra_cost_usd"] = str(cell["max_extra_cost_usd"])
    return dict(
        cutoff_exclusive=utc(end),
        windows=windows,
        bounded_wire_audit=audit,
        files_sha256=fingerprints,
        affected_ledger_rows_sha256=digest.hexdigest(),
        per_control=per_control,
        distinct_markets_with_unknown_fills=len(affected),
        confirmed_positions=confirmed,
        per_scenario=cells,
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, ensure_ascii=False))
