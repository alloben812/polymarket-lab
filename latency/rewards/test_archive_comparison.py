import pytest

from .archive_comparison import half
from .formula import evaluate


def book(bid, ask, top_size="20"):
    return {
        "bids": [[str(bid), top_size]],
        "asks": [[str(ask), top_size]],
        "tick_size": "0.01",
    }


def test_zero_visible_competition_can_leave_best_quote_unscored():
    yes, no = book(0.04, 0.94), book(0.06, 0.96)
    k = evaluate(yes, no, 20, 4.5)
    assert (k["competitor"], k["share"]) == (0, 0)
    own, other, bid, ask = half(yes, 20, 4.5)
    assert own > 0 and other == 0 and (bid, ask) == pytest.approx((0.46, 0.52))


def test_half_band_requires_minimum_size_on_each_side_and_post_only():
    assert half(book(0.04, 0.94, "19"), 20, 4.5) is None
    # The midpoint of size-qualified levels can be far away from a tighter raw ask.
    y = book(0.04, 0.94)
    y["asks"].append(["0.05", "1"])
    assert half(y, 20, 4.5) is None
