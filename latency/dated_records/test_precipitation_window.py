from decimal import Decimal
import gzip
import json

import pytest
import zstandard
from . import precipitation_window as win


def source(
    price,
    issued="2026-11-29T06:00:00.000Z",
    received="2026-12-01T00:19:00.000Z",
    pid="CLI-1",
    station="CENTRAL PARK NY",
):
    return dict(
        station=station,
        pil="CLINYC",
        issued_utc=issued,
        first_text_seen_utc=received,
        product_id=pid,
        decision_protocol_utc=win.utc(win.millis(issued) + 600_000),
        value_status="numeric",
        precip_inches=price,
        text_sha256=pid + price,
    )


def test_previous_issuance_and_actual_first_local_time():
    earlier = source("5.02")
    later = source("5.70", issued="2026-11-30T21:54:00.000Z", pid="CLI-2")
    info = win.label_history({"upper_exclusive": "4.25"}, [earlier, later], later)
    assert (
        info["dead_by_publication"]
        and info["first_qualifying_issuance"]["product_id"] == "CLI-1"
    )
    assert info["dead_known_on_mac"] and not info["mac_knew_at_protocol_mark"]
    assert info["first_local_receipt_utc"] == earlier["first_text_seen_utc"]
    assert not win.label_history({"upper_exclusive": "5.75"}, [later], later)[
        "dead_by_publication"
    ]
    with pytest.raises(ValueError, match="wrong weather series"):
        win.label_history(
            {"upper_exclusive": "4.25"},
            [source("7.05", station="SEATTLE WA WFO")],
            later,
        )


def test_conflicting_same_issue_blocks_crossing():
    a = source("2.05")
    res = win.label_history({"upper_exclusive": "2"}, [a, source("2.04")], a)
    assert res["dead_by_publication"] is None and res["conflicting_bulletins"] == [
        "CLI-1"
    ]


def raw_book(ask_levels):
    return dict(
        market="cid",
        asset_id="101",
        timestamp="500",
        hash="clobhash",
        bids=[["0.01", "10"]],
        asks=ask_levels,
    )


def test_full_direct_book_checks_threshold_units_and_receipt_boundary():
    pkt = {"sent_ms": 640, "received_ms": 710}
    raw = raw_book([["0.99", "12"], ["0.985", "3"], ["0.980", "10.50"]])
    b = win.depth(raw, "cid", "101", pkt, 0)
    assert b["best_ask"] == "0.980" and b["request_elapsed_ms"] == 70
    assert Decimal(b["shares_at_or_below_limit"]) == Decimal("13.50")
    assert Decimal(b["cost_usd_at_or_below_limit"]) == Decimal("13.245")
    p = win.nearest([b], 700)
    assert p["before_or_at"] is None and not p["direct_receipt_at_mark"]
    assert (
        p["strictly_after"]["request_straddles_mark"]
        and p["strictly_after"]["receipt_minus_mark_ms"] == 10
    )
    assert win.nearest([b], 710)["direct_receipt_at_mark"]
    with pytest.raises(ValueError, match="identity"):
        win.depth(raw, "cid", "999", pkt, 0)
    with pytest.raises(ValueError, match="incomplete"):
        win.depth({k: v for k, v in raw.items() if k != "asks"}, "cid", "101", pkt, 0)
    empty = win.depth(raw_book([]), "cid", "101", pkt, 0)
    assert empty["best_ask"] is None and empty["shares_at_or_below_limit"] == "0"


def test_partial_global_minute_requires_local_identity_usable_packet_and_footer(
    tmp_path,
):
    path = tmp_path / "0.zst"
    header = {"type": "start", "minute": 0}
    footer = {"type": "end", "minute": 0, "finished_ms": 1000, "books_complete": False}
    pkt = {
        "type": "books",
        "sent_ms": 640,
        "received_ms": 710,
        "books": [raw_book([["0.98", "1"]])],
    }

    def save(rows):
        path.write_bytes(
            zstandard.ZstdCompressor().compress(
                b"".join(
                    json.dumps(r, separators=(",", ":")).encode() + b"\n" for r in rows
                )
            )
        )

    save([header, pkt, footer])
    obs = win.c12_minute(path, 0, {"101": "cid"})
    assert len(obs["books"]) == 1 and obs["books_complete"] is False
    save([header, pkt, pkt, footer])
    obs = win.c12_minute(path, 0, {"101": "cid"})
    assert not obs["books"] and obs["routing_or_depth_faults"]
    save([header, pkt])
    with pytest.raises(ValueError, match="unsealed"):
        win.c12_minute(path, 0, {"101": "cid"})


def test_published_subset_replays_all_six_markets():
    b = json.loads(
        gzip.decompress(
            (win.CODE / "precipitation_window_inputs_20261201.json.gz").read_bytes()
        )
    )
    r = win.report(b, win.PRODUCT)
    p = json.loads((win.CODE / "precipitation_window_20261201.json").read_bytes())
    assert p == r
    assert (
        len(r["markets"]) == 6
        and sum(m["cli_label"]["dead_by_publication"] for m in r["markets"]) == 4
    )
    assert all(
        not s["at"]["protocol"]["direct_receipt_at_mark"]
        for m in r["markets"]
        for s in m["books"].values()
    )
