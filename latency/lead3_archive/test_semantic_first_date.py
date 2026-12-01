from decimal import Decimal

import pytest

from .semantic_first_date import verify_fill


def fill():
    return dict(
        status="filled",
        shares="10",
        cost_usd="9.50475",
        fee_usd="0.00475",
        limit=".951",
        fill_levels=[[".95", "10"]],
    )


def test_partial_fill_has_fixed_fee_and_obeys_budget_and_minimum():
    row = fill()
    verify_fill(row, "5")
    for change in (
        dict(cost_usd="9.50"),
        dict(fee_usd=".00474"),
        dict(shares="9"),
        dict(limit=".949"),
        dict(fill_levels=[]),
    ):
        with pytest.raises(ValueError):
            verify_fill({**row, **change}, "5")
    with pytest.raises(ValueError):
        verify_fill(row, Decimal("11"))
    with pytest.raises(ValueError, match="principal budget"):
        verify_fill({**row, "fill_levels": [[".95", "20"]]}, 5)


def test_missed_order_records_no_exposure():
    row = dict(status="missed", shares="0", cost_usd="0")
    verify_fill(row, 5)
    with pytest.raises(ValueError):
        verify_fill({**row, "cost_usd": ".01"}, 5)


def test_fee_matches_registered_per_level_rounding_at_decimal_half_step():
    row = dict(
        status="filled",
        shares="10.26666666666666666666666667",
        cost_usd="10.00260",
        fee_usd="0.00260",
        limit="0.975",
        fill_levels=[["0.974", "10"], ["0.975", "0.2666666666666666666666666667"]],
    )
    verify_fill(row, 5)
    with pytest.raises(ValueError, match="fee or cost"):
        verify_fill({**row, "cost_usd": "10.00259", "fee_usd": "0.00259"}, 5)
