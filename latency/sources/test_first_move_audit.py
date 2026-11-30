from collections import Counter
from decimal import Decimal

from latency.sources.first_move_audit import sensitivity
from latency.sources.first_reaction import Tape, observe


def test_partitioned_bracket_matches_every_millisecond_for_both_legs():
    tape = Tape(["a", "b"])
    # Include same-ms arrivals and a print on the exact 60 s horizon.
    bbo = (Decimal(".4"), Decimal(".6"))
    moved = (Decimal(".5"), Decimal(".6"))
    tape.rows = {
        "a": [
            (10, "quote", bbo),
            (110, "quote", moved),
            (116, "print", "BUY"),
            (60121, "print", "SELL"),
        ],
        "b": [(10, "quote", bbo), (110, "quote", (Decimal(".4"), Decimal(".5")))],
    }
    tape.confirmed = 70000
    m = {"tokens": {"Yes": "a", "No": "b"}}
    f = {
        "received_ms": 125,
        "previous_ms": 100,
        "source_ms": None,
        "token": "a",
        "outcome": "Yes",
        "source": "test",
    }
    s = sensitivity(m, f, tape, 70000)
    assert s["possible_anchor_ms"] == 26
    for metric in ("quote", "trade"):
        counts = Counter()
        times = set()
        for point in range(100, 126):
            data = observe(m, dict(f, source_ms=point), tape, 70001, 70000)[metric]
            counts[data["quality"]] += 1
            if data["received_ms"] is not None:
                times.add(data["received_ms"])
        assert counts == s["metrics"][metric]["anchor_ms_by_quality"]
        assert sorted(times) == s["metrics"][metric]["possible_first_market_ms"]
