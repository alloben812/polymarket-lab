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


def test_reconnect_waits_for_new_snapshot_and_five_seconds(tmp_path):
    from .seattle_cli_window import prints_and_tops
    from .test_recorder import universe, write_slot

    u = universe(tmp_path / "catalog.json")
    t = 100 * NS
    snap = ["s", 0, 100, [["0.55", "20"]], [["0.66", "30"]]]
    update = ["d", 0, 101, [["BUY", "0.56", "30", "0.56", "0.66"]]]
    old = write_slot(tmp_path, u, t, [(t + NS, [snap])], t + 11 * NS, t + 10 * NS)
    # Even a carried checkpoint is insufficient after an unobserved interval.
    write_slot(
        tmp_path,
        u,
        t + 15 * NS,
        [(t + 16 * NS, [update]), (t + 22 * NS, [["s", 0, 102, *snap[3:]]])],
        t + 31 * NS,
        t + 30 * NS,
        cache=old,
    )
    tape = prints_and_tops(tmp_path, "11", t, t + 30 * NS)
    (gap,) = tape["depth_gaps"]
    assert gap["last_confirmed_ns"] == t + 10 * NS
    assert gap["first_new_receipt_ns"] == t + 16 * NS
    assert gap["first_valid_depth_ns"] == t + 22 * NS
    levels = tape["mirrored_eligible_changes"]
    assert five_seconds(levels, t + 10 * NS)
    for second in (12, 16, 21, 22, 26):
        assert five_seconds(levels, t + second * NS) is None
    assert five_seconds(levels, t + 27 * NS) == {Decimal("0.45"): Decimal("20")}
    partial = prints_and_tops(tmp_path, "11", t, t + 14 * NS)
    assert partial["depth_gaps"][0]["first_valid_depth_ns"] is None
    assert five_seconds(partial["mirrored_eligible_changes"], t + 13 * NS) is None
