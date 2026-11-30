import hashlib

import pytest

from latency.tape_sweep import signal_audit as audit


def test_selection_is_reproducible_even_if_profit_and_hash_lists_overlap():
    names = [f"family-{i}" for i in range(82)]
    ordered = sorted(names, key=lambda n: hashlib.sha1(n.encode()).hexdigest())
    ranks = {fam: (10 if fam in ordered[:5] else 0) for fam in names}
    inputs = [{"family": f, "stale_profit_after5s": ranks[f]} for f in reversed(names)]
    assert audit.select(inputs) == sorted(ordered[:5]) + ordered[5:10]


def test_adapter_preserves_order_outcomes_and_trade_side_without_wallets():
    trades = [(4, 1, 0, 0.7, 30, "unused"), (4, 0, 1, 0.3, 9, "unused")]
    assert audit.plain_rows(trades) == [
        {"t": 4, "side": "BUY", "o": "0", "p": 0.7, "z": 30},
        {"t": 4, "side": "SELL", "o": "1", "p": 0.3, "z": 9},
    ]
    with pytest.raises(ValueError, match="invalid side or outcome"):
        audit.plain_rows([(4, 7, 0, 0.1, 1, "unused")])


def test_reversions_and_cash_rounding_are_compared_separately():
    reg = {
        "events": 6,
        "confirmed": 4,
        "reverted": 2,
        "stale_profit_after5s": 10.41,
        "stale_profit_after5s_per_week": 0.81,
        "sims": {"R1|5|50|1": {"per_week": 1.11, "early": 6.87, "late": 7.4}},
    }
    got = {
        "protocol": {
            "events": 5,
            "confirmed": 4,
            "stale_5plus": 10,
            "stale_5plus_per_week": 0.8,
            "R1_5_50_per_week": 1.12,
            "R1_5_early_late": [6.9, 7.4],
        }
    }
    m = audit.compare(reg, got)
    assert m["reverted"]["difference"] == -1
    assert m["confirmed"]["matches_printed_precision"]
    assert m["profit_after5_total"]["matches_printed_precision"]
    assert m["profit_after5_total"]["difference"] == -0.41
    assert not m["r1_weekly"]["matches_printed_precision"]
