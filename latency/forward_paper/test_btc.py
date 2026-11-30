from collections import deque

import numpy as np
import pytest

from latency.forward_paper import btc
from pmlab.fair import fair_up
from pmlab.px import Px


def test_exchange_time_trade_closes_before_incoming_price_timer_and_late_immutable():
    closes = []
    engine = btc.BtcEngine(
        closes.append, lambda msg: pytest.fail("cold model produced signal")
    )
    assert engine.trade(1005, 10, "100.05", 1010) == "accepted"
    assert engine.trade(1080, 11, "101.05", 1081) == "accepted"
    # Another trade, delivered later in that second with an older exchange stamp.
    assert engine.trade(1020, 12, 98, 1090) == "accepted"
    assert engine.trade(2000, 13, 202, 2100) == "accepted"
    assert closes == [
        {
            "s": 1,
            "t_d": 2100,
            "close": 101.05,
            "closed_by": "trade",
            "trades": 3,
            "carried": False,
        }
    ]
    engine.timer(3349, 100)  # Binance = 3249 ms
    assert len(closes) == 1
    engine.timer(3350, 100)
    assert closes[-1] == {
        "s": 2,
        "t_d": 3350,
        "close": 202,
        "closed_by": "timer",
        "trades": 1,
        "carried": False,
    }
    assert engine.trade(2999, 14, 1000, 3390) == "late"
    assert engine.trade(2999, 14, 1000, 3400) == "duplicate"
    engine.timer(4350, 100)
    assert closes[-1] == {
        "s": 3,
        "t_d": 4350,
        "close": 202,
        "closed_by": "timer",
        "trades": 0,
        "carried": True,
    }
    assert [r["close"] for r in closes] == [101.05, 202, 202]


def test_gap_invalidates_history_and_never_interpolates_unobserved_reference():
    closes = []
    engine = btc.BtcEngine(closes.append, lambda _: None)
    engine.trade(1000, 100, 99, 1010)
    engine.trade(2000, 101, 105, 2010)
    assert list(engine.history) == [99]
    assert engine.trade(10000, 103, 165, 10001) == "gap"
    assert not engine.history and engine.sec == 10
    assert len(closes) == 1
    engine.timer(11250, None)
    assert len(closes) == 1
    engine.timer(11250, 0)
    assert closes[-1]["close"] == 165
    engine.reset()
    engine.timer(12250, 0)
    assert len(closes) == 2


@pytest.mark.parametrize(("direction", "side"), [(1, "Up"), (-1, "Down")])
def test_full_stream_matches_frozen_two_clock_estimates_and_retries_each_second(
    direction, side
):
    start = 3000
    sec0 = start - 910
    all_prices = []
    observations = []
    engine = btc.BtcEngine(lambda _: None, observations.append)
    for i, sec in enumerate(range(sec0, start + 300)):
        price = 100000 + (80 * direction if sec > start + 100 else 0)
        all_prices.append(price)
        engine.trade(sec * 1000 + 3, i, price, sec * 1000 + 25)
    # First and last included closed seconds match the frozen inclusive clock boundaries.
    assert [e["s"] for e in observations] == list(range(start + 239, start + 298))
    assert {e["side"] for e in observations} == {side}
    o = observations[20]
    assert o["t_d"] == (o["s"] + 1) * 1000 + 25
    px = Px(np.arange(sec0, start + 300), np.array(all_prices, dtype=float))
    for step, field in ((0, "f_up"), (2, "f_up_prev")):
        assert o[field] == pytest.approx(fair_up(px, o["s"] - step, start))
    assert o["K"] == 100000 and o["EA"] == pytest.approx(100000 + 80 * direction)
    assert o["EA_prev"] == pytest.approx(100000 + 80 * direction)
    assert o["sigma_model"] == pytest.approx(1.3 * px.sigma(o["s"]))
    assert o["limit"] == pytest.approx(min(o["f_s"], o["f_prev"]) - 0.02)
    assert btc.check_ask(o, 0.50) == "trigger"
    assert btc.check_ask(o, o["limit"]) == "trigger"
    assert btc.check_ask(o, 0.49) == "not_by_price"
    assert btc.check_ask(o, o["limit"] + 0.0001) == "not_by_price"
    assert btc.check_ask(o, None) == "no_book"


def test_two_clocks_and_basis_must_both_pass_no_lookahead():
    start = 3000
    sec = start + 240
    ts = np.arange(sec - btc.HISTORY + 1, sec + 1)
    prices = [100000 + 80 * (t >= sec - 1) for t in ts]
    assert btc.candidate(sec, 0, deque(prices), fair_up) is None
    prices = [100000 + 10 * (t > start + 20) for t in ts]
    assert btc.candidate(sec, 0, deque(prices), fair_up) is None
    assert btc.candidate(sec, 0, deque(prices[1:]), fair_up) is None


def test_measured_delay_floor_and_seconds_units():
    assert btc.decision_delay([200, 400], [1100, 1300]) == pytest.approx(
        0.38 + 1.2 + 0.25
    )
    assert btc.decision_delay([], [100]) == 1.0
    assert btc.decision_delay([10], []) is None
    with pytest.raises(ValueError, match="timing"):
        btc.decision_delay([10], [-1])
