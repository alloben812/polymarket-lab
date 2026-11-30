import pyarrow as pa

from .stale_parts import combine, counts
from .stale_report import between_observations, classify_window
from .stale_scan import accepted


def test_receive_clock_bounds_and_btc_window():
    a, b = b"1" * 32, b"2" * 32
    col = {
        "market": pa.array([a, a, a, a, a, b]),
        "timestamp": pa.array(
            [1_999, 62_000, 301_000, 3_601_000, 999, 121_000],
            type=pa.timestamp("ms", tz="UTC"),
        ),
        "recv_lag_ms": pa.array([-999, -1000, 0, 0, -1, 0]),
        "event_type": pa.array(
            [
                "book",
                "last_trade_price",
                "price_change",
                "best_bid_ask",
                "last_trade_price",
                "x",
            ]
        ),
    }
    out = counts(col, 1000, {a.hex(): 0})
    assert (out["input"], out["inside"]) == (6, 4)
    assert out["markets"][a.hex()] == [3, 35, 33, 2]
    assert out["markets"][b.hex()] == [1, 4, 0, 0]
    assert out["btc"][a.hex()] == [
        [0, 1, 0],
        [0, 0, 1],
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0],
    ]
    total = {"input": 0, "inside": 0, "markets": {}, "btc": {}}
    for _ in range(2):
        combine(total, out)
    assert total["markets"][a.hex()] == [6, 35, 33, 2]
    assert total["btc"][a.hex()][0] == [0, 2, 0]


def test_missing_or_empty_and_lifecycle():
    empty = [[0, 0, 0]] * 5
    assert classify_window(empty, True, True)["empty_minutes"] == 5
    assert classify_window(empty, True, False)["empty_minutes"] is None
    assert classify_window(empty, False, True)["empty_minutes"] is None
    assert classify_window([[0, 1, 0]] * 5, True, False)["empty_minutes"] == 0
    assert classify_window(empty, True, True)["independent_activity"] == "unknown"
    base = {"end_ms": 300000, "close_ms": 300000, "accept_ms": 0}
    assert accepted(base, 0)
    for key, value in [
        ("close_ms", None),
        ("end_ms", 300001),
        ("accept_ms", 1),
        ("close_ms", 299999),
    ]:
        assert not accepted(dict(base, **{key: value}), 0)


def test_internal_and_hour_boundary_gaps():
    assert between_observations(0) == []
    assert between_observations((1 << 2) | (1 << 8) | (1 << 12)) == [(3, 8), (9, 12)]
    assert between_observations((1 << 58) | (1 << 63)) == [(59, 63)]


def test_doge_bbo_uses_causal_rows_and_compares_tokens_separately():
    from decimal import Decimal as D
    from .stale_doge import audit

    book = dict(bids=[["0.04", "2"]], asks=[["0.045", "3"]])
    inverse = dict(bids=[["0.955", "3"]], asks=[["0.96", "2"]])
    decision = dict(token="B", t_d=20, books={"A": book, "B": inverse})
    rows = [
        (12, 1, 1, "B", "price_change", False, (None, None)),
        (18, 2, 2, "A", "best_bid_ask", True, (D(".04"), D(".09"))),
        (23, 3, 3, "A", "best_bid_ask", True, (D(".03"), D(".09"))),
    ]
    points = audit({"canonical": "A"}, [decision], rows)["points"]
    canonical, opposite = points[0]["tokens"].values()
    assert canonical["standalone"]["received_ms"] == 18 and canonical["equal"] is False
    assert opposite["standalone"]["pair"] == ("0.91", "0.96")
    assert opposite["equal"] is False
    assert points[1]["tokens"]["Up"]["standalone"]["received_ms"] == 23
