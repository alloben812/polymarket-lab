from decimal import Decimal

from .tape_check import Quotes, convention, disk_scenarios
from .capture import S


def test_convention_at_or_through_either_side_with_one_visible_level():
    print_ = {"price": "0.50", "side": "SELL"}
    assert convention(print_, {"bid": Decimal("0.51"), "ask": None}) == "taker"
    assert convention(print_, {"bid": None, "ask": Decimal("0.49")}) == "maker"
    assert (
        convention(print_, {"bid": Decimal("0.51"), "ask": None}, True) == "one_sided"
    )
    assert (
        convention(print_, {"bid": None, "ask": Decimal("0.51")})
        == "missing_relevant_side"
    )
    assert (
        convention(print_, {"bid": Decimal("0.49"), "ask": Decimal("0.51")})
        == "inside_spread"
    )
    assert (
        convention(print_, {"bid": Decimal("0.52"), "ask": Decimal("0.51")})
        == "locked_crossed"
    )


def test_quotes_respect_local_and_venue_time_cutoffs_and_gap():
    quotes = Quotes()
    fields = dict(asset_id="t", condition_id="c")
    quotes.update(
        dict(
            **fields,
            kind="book",
            recv_ns=1 * S,
            venue_ms=800,
            bids=[["0.49", "2"]],
            asks=[["0.50", "3"]],
        )
    )
    quotes.update(
        dict(
            **fields,
            kind="price_change",
            recv_ns=3 * S,
            venue_ms=3300,
            side="SELL",
            price="0.5",
            size="0",
            best_bid="0.50",
            best_ask="0.51",
        )
    )
    quotes.update(
        dict(
            **fields,
            kind="best_bid_ask",
            recv_ns=4 * S,
            venue_ms=2900,
            best_bid="0.55",
            best_ask="0.56",
        )
    )
    t = dict(
        **fields,
        kind="last_trade_price",
        recv_ns=4 * S,
        venue_ms=3200,
        price="0.5",
        side="BUY",
    )
    last, strict, one_second, ties = quotes.compare(t)
    assert last["recv"] == 3 * S and strict["recv"] == S and ties == 1
    assert convention(t, last) == "maker" and convention(t, strict) == "taker"
    assert one_second == last
    quotes.gap({"condition_id": "c"})
    assert quotes.compare(t) == (None, None, None, 0)


def test_disk_projection_uses_allocated_blocks_and_removes_startup(tmp_path):
    files = [
        dict(first_ns=0, allocated_bytes=100, logical_bytes=80),
        dict(first_ns=S, allocated_bytes=900, logical_bytes=600),
        dict(first_ns=10 * S, allocated_bytes=100, logical_bytes=90),
    ]
    d = disk_scenarios(files, 1, tmp_path / "missing.sqlite", 20 * S)
    assert d["allocated_bytes"] == 1100 and d["logical_bytes"] == 770
    assert d["steady_allocated_bytes"] == 100 and d["steady_seconds"] == 10
    assert d["week_at_post_startup_rate_bytes"] == 7 * 86400 * 10
