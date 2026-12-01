from decimal import Decimal

from .seatac_cli_window import NS, budget, five_seconds, ticks


def change(second, levels):
    return dict(as_of_recv_ns=second * NS, eligible_mirrored_no_asks=levels)


def test_continuous_minimum_no_future_and_gap():
    tape = [
        change(0, [["0.40", "10"], ["0.50", "3"]]),
        change(8, [["0.40", "8"]]),
        change(10, [["0.40", "12"], ["0.50", "2"]]),
        change(11, None),
    ]
    assert five_seconds(tape, 10 * NS) == {Decimal("0.40"): Decimal(8)}
    assert five_seconds(tape, 11 * NS) is None
    assert five_seconds(tape, 4 * NS) is None


def test_reentry_needs_a_witnessed_removal_and_causal_memory_starts_fresh():
    price = [["0.44", "15"]]
    tape = [
        change(0, price),
        change(10, [["0.44", "25"]]),
        change(120, []),
        change(121, price),
    ]
    out = ticks(tape, 5 * NS, 190 * NS)
    assert [bool(x["fresh_levels"]) for x in out] == [True, False, False, True]
    assert ticks(tape, 65 * NS, 70 * NS)[0]["fresh_levels"] == [["0.44", "25"]]


def test_cash_cap_includes_fee_and_binary_loss():
    q = budget(
        {
            Decimal("0.44"): Decimal("15"),
            Decimal("0.45"): Decimal("40"),
            Decimal("0.46"): Decimal("59.76"),
        }
    )
    assert q["total_usd"] == "50.000000"
    assert q["shares"] == "109.626841"
    assert q["fee_usd"] == "0.271653"
    assert q["net_if_no_wins_usd"] == "59.626841"
    assert q["net_if_no_loses_usd"] == "-50.000000"
