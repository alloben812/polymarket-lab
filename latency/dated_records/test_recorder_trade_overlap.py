from decimal import Decimal
from .recorder_trade_overlap import compare


def test_keep_multiplicities_without_mirroring_or_forcing_pairs():
    row = dict(
        cid="c",
        token="yes",
        side="BUY",
        size=Decimal(5),
        price=Decimal("0.34"),
        ms=20_000,
        recv_ns=20_100_000_000,
    )
    ws = [row, dict(row, ms=21_000), dict(row, token="no", ms=13_000, side="SELL")]
    api = [
        row,
        dict(row, ms=21_000),
        dict(row, side="SELL", ms=13_000),
        dict(row, token="no", side="SELL", ms=10_999),
    ]
    r = compare(ws, api)
    assert (
        r["ambiguous_ws"],
        r["ambiguous_api"],
        r["same_token_side_size_time_unambiguous"],
    ) == (2, 2, 0)
    assert (
        r["no_time_side_size_counterpart_ws"],
        r["no_time_side_size_counterpart_api"],
    ) == (1, 2)
    near = compare([row], [dict(row, ms=22_000, price=Decimal("0.34001"))])
    assert (
        near["same_token_side_size_time_unambiguous"] == 1
        and near["exact_reported_price"] == 0
    )


def test_exact_examples_with_a_sell_only_among_differing_prices():
    buy = dict(
        cid="c",
        token="yes",
        side="BUY",
        price=Decimal("0.8"),
        size=Decimal(10),
        ms=2000,
        recv_ns=2000000000,
    )
    sell = dict(buy, side="SELL", price=Decimal("0.79"))
    r = compare([buy, sell], [buy, dict(sell, price=Decimal("0.789"))])
    assert [e["side"] for e in r["distinct_exact_examples"]] == ["BUY"]
    assert [e["side"] for e in r["price_differences"]] == ["SELL"]
