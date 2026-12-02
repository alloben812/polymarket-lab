"""Check what the two independent recorders saw during the 21:32 sports gap."""

from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
from hashlib import file_digest, sha256
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.forward_paper.postgame_overlap_1722 import report as btc_report
from latency.postgame.engine import CELLS
from latency.postgame.first_fill import ROOT
from latency.run import DATA
from latency.sources.analyze import read_feed


START_NS, END_NS = 1796247172559466000, 1796247264121727000
SEGMENT = "1796247043198"
BTC_FILES = {
    29937452: "c65030e3cbd9d804ecc205a57540f8e63c376a3362ee82120a8bf7a8f829f4c4",
    29937453: "7e3cfb768126f9527bd84030f527bd96d93928e9b4d997500928ac85f3e160b8",
    29937454: "053427767afa96b61b84057a4c92d6fb861f26f03b16fb87fa24d0d9cfaf2e83",
}


def check_print(stamp, market, event, orders):
    token, side, price = event["asset_id"], event["side"], Decimal(event["price"])
    assert side in ("BUY", "SELL") and Decimal(event["size"]) > 0
    outcome = next(k for k, v in market["tokens"].items() if v == token)
    matches = []
    for cell, target in sorted(orders.items()):
        assert target in market["tokens"].values()
        direct = token == target
        equivalent = price if direct else 1 - price
        if side == ("SELL" if direct else "BUY") and equivalent <= CELLS[cell][1]:
            matches.append(cell)
    return [stamp, market["slug"], outcome, side, str(price), event["size"], matches]


def report():
    folder = DATA / "sources" / SEGMENT
    receipt = json.loads((folder.parent / "reduced" / (SEGMENT + ".json")).read_bytes())
    start, end = START_NS // 1_000_000, END_NS // 1_000_000
    with closing(sqlite3.connect((ROOT / "paper.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        cells = dict(db.execute(
            "SELECT cid, count(*) FROM audit WHERE kind='censored' AND at_ns=? GROUP BY cid",
            (START_NS,),
        ))
        placements = defaultdict(dict)
        for cid, cell, side in db.execute(
            """SELECT g.cid, g.cell, p.body->>'$.side' FROM audit g
               JOIN audit p ON p.cid=g.cid AND p.cell=g.cell
               WHERE g.kind='censored' AND g.at_ns=? AND p.kind='placed' AND p.at_ns<g.at_ns""",
            (START_NS,),
        ):
            assert cell not in placements[cid]
            placements[cid][cell] = side
        assert cells == {cid: len(orders) for cid, orders in placements.items()}
    manifest = (folder / "manifest.json").read_bytes()
    assert sha256(manifest).hexdigest() == receipt["manifest_sha256"]
    overlaps = {
        m["slug"]: m for m in json.loads(manifest)["markets"] if m["condition_id"] in cells
    }
    tokens = {token: slug for slug, m in overlaps.items() for token in m["tokens"].values()}
    counts = {slug: Counter() for slug in overlaps}
    prints = []
    all_market = 0
    highwater = before = after = None
    boundary = Counter()
    book_hash = receipt["files"]["book.jsonl.gz"]
    with transfer_lock(DATA):
        path = folder / "book.jsonl.gz"
        with path.open("rb") as stream:
            assert file_digest(stream, "sha256").hexdigest() == book_hash
        for row in read_feed(path):
            stamp, kind = row["ms"], row["t"]
            assert highwater is None or stamp >= highwater
            highwater = stamp
            if start <= stamp <= end:
                assert kind != "gap"
            if kind != "market":
                continue
            if stamp in (start, end):
                boundary[stamp] += 1
            if stamp <= start:
                before = stamp
            elif stamp >= end:
                if after is None:
                    after = stamp
            else:
                all_market += 1
                event = row["e"]
                slug = tokens.get(event["asset_id"])
                if slug is not None:
                    counts[slug][event["event_type"]] += 1
                    if event["event_type"] == "last_trade_price":
                        market = overlaps[slug]
                        orders = placements[market["condition_id"]]
                        prints.append(check_print(stamp, market, event, orders))
    assert before is not None and after is not None
    return {
        "gap_ns": [START_NS, END_NS],
        "censored_markets": len(cells),
        "censored_orders": sum(cells.values()),
        "c5_book_sha256": book_hash,
        "c5_manifest_sha256": receipt["manifest_sha256"],
        "c5_market_rows_strictly_inside": all_market,
        "c5_excluded_boundary_rows": boundary,
        "c5_frame_before_and_after_ms": [before, after],
        "overlapping_markets": {
            slug: {"censored_orders": cells[m["condition_id"]], "events": counts[slug]}
            for slug, m in overlaps.items()
        },
        "reported_trades_and_cells_matching_side_price": prints,
        "btc_files": BTC_FILES,
        "btc": btc_report(START_NS, END_NS, BTC_FILES),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
