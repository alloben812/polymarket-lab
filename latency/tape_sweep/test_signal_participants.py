import json
from collections import defaultdict

import pytest

from latency.tape_sweep.signal_participants import (
    Buyer,
    median_delay,
    public_top,
    record_market,
)


def event(t, i, payout, mark=0.75):
    return dict(
        i=i, t0=t, cid="test", res=payout, P10=mark, rate=0.05, anchor_price0=0.25
    )


def test_single_attribution_across_boundary_and_ties_without_exporting_tags():
    first = "a" * 16
    second = "b" * 16
    rows = [
        [0, 1, 0, 0.25, 2, first],
        [599, 0, 1, 0.75, 2, first],
        [600, 0, 1, 0.75, 2, second],
        [600, 1, 0, 0.25, 2, second],
        [600, 1, 1, 0.75, 2, first],
        [1200, 0, 0, 0.25, 2, second],
    ]
    actors = defaultdict(Buyer)
    count, skipped = record_market(actors, [event(0, 0, 1), event(600, 3, 1)], rows)
    assert (count, skipped) == (6, 2)
    assert actors[first].events == actors[second].events == 2
    assert actors[first].delays == {0: 2, 599: 1}
    assert actors[first].won == 2
    assert actors[first].pnl == pytest.approx(
        2 * (1 - 0.25) * 2 - 0.75 * 2 - 3 * 2 * 0.05 * 0.25 * 0.75
    )
    public = public_top(actors)
    assert first not in json.dumps(public) and second not in json.dumps(public)
    assert public[0]["alias"] == "Участник 01"
    assert len(public) == 2


def test_unresolved_is_not_a_loss_and_median_weights_all_prints():
    actors = defaultdict(Buyer)
    rows = [[5, 1, 0, 0.25, 2, "a" * 16]]
    record_market(actors, [event(5, 0, None)], rows)
    assert actors["a" * 16].prints == 1 and actors["a" * 16].settled == 0
    assert public_top(actors) == []
    assert median_delay({1: 2, 7: 2}) == 4 and median_delay({0: 1, 5: 3, 8: 1}) == 5
    with pytest.raises(ValueError, match="anchor"):
        record_market(actors, [dict(event(5, 0, 1), anchor_price0=0.99)], rows)
