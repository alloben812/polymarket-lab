from datetime import datetime, timezone
from decimal import Decimal

import pytest

from latency.book_gate.frames import (
    canonical_asset,
    frame,
    frames,
    receive_key,
    replay_selected_market,
)


MARKET = b"a" * 32
ASSET = (13).to_bytes(32)
OTHER = (24).to_bytes(32)


def row(stamp, ordinal, bid, ask, asset=ASSET, kind="book"):
    return {
        "market": MARKET,
        "asset_id": asset,
        "event_type": kind,
        "timestamp": stamp,
        "recv_lag_ms": 5,
        "row_ordinal": ordinal,
        "sequence": ordinal,
        "bids": [{"price": Decimal(bid), "size": Decimal(8)}],
        "asks": [{"price": Decimal(ask), "size": Decimal(8)}],
        "best_bid": Decimal(bid),
        "best_ask": Decimal(ask),
    }


def test_receive_clock_and_provenance_tie():
    first = row(datetime(1970, 1, 1, tzinfo=timezone.utc), 4, ".4", ".42")
    second = dict(first, row_ordinal=1, sequence=5)
    assert receive_key(first) < receive_key(second)
    assert frame(first, "13")["received_ns"] == 5_000_000
    assert len(list(frames([first, second], MARKET, "13"))) == 2
    with pytest.raises(ValueError, match="unordered"):
        list(frames([second, first], MARKET, "13"))


def test_filter_and_identifiers():
    b = row(0, 2, ".4", ".42", OTHER)
    assert frame(b, "13") is None
    trade = dict(
        b,
        event_type="last_trade_price",
        price=Decimal(".4"),
        size=Decimal(10),
        side="BUY",
    )
    assert frame(trade, "13")["payload"]["asset_id"] == "24"
    with pytest.raises(ValueError, match="mixed"):
        list(frames([b], b"x" * 32, "13"))
    with pytest.raises(ValueError, match="ambiguous"):
        canonical_asset(["13", "24"], {"13": 3, "24": 3})


def test_unresolved_winner_stops_scoring():
    no_winner = dict(
        row(0, 0, ".4", ".42"), event_type="market_resolved", winning_asset_id=None
    )
    with pytest.raises(ValueError, match="unknown winner"):
        frame(no_winner, "13")


def test_archive_rows_reach_shared_replay():
    meta = dict(
        tokens=["24", "13"],
        start_ms=0,
        qualifying=True,
        market_id="m",
        game_id="g",
        fee_rate=0.05,
        delay_s=1,
    )
    rows = [
        row(0, 0, ".4", ".42"),
        row(41_000, 2, ".48", ".50"),
        row(47_005, 3, ".48", ".50", kind="best_bid_ask"),
        row(641_005, 4, ".48", ".50", kind="best_bid_ask"),
        row(643_000, 5, ".48", ".50", kind="best_bid_ask"),
    ]
    measured = replay_selected_market(meta, rows, MARKET, {"13": 3, "24": 0})
    assert len(measured["events"]) == 1
    event = measured["events"][0]
    assert event["primary"] and event["direction"] == 1
    cell = event["cells"]["5/50"]
    assert cell["shares"] == 8 and cell["fee"] == pytest.approx(0.1)
    assert cell["net_mid"] == pytest.approx(-0.18)
    assert cell["net_exit"] < cell["net_mid"]
