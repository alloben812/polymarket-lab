from collections import defaultdict
import io
import json

import numpy as np
import pytest

from latency.tape_sweep import signal_prize as sp


def test_direction_opposite_side_price_band_boundaries_and_shares():
    rows = [
        [9, 1, 0, 0.05, 5000],  # prior to arrival
        [10, 0, 0, 0.20, 80],  # sell of our side
        [10, 1, 1, 0.80, 80],  # buy opposite
        [10, 1, 0, 0.40, 10],  # 5 at 0.40
        [10, 0, 1, 0.58, 10],  # 5 at 0.42 exactly
        [11, 0, 1, 0.57, 10000],  # above ceiling, regardless of size
        [39, 1, 0, 0.30, 4],  # last included second
        [40, 1, 0, 0.30, 20],  # right edge, excluded
    ]
    cost, fee, qty = sp.fills(rows, [r[0] for r in rows], 10, 0, 0.05)
    np.testing.assert_allclose(cost, 4.7)
    np.testing.assert_allclose(qty, 12)
    np.testing.assert_allclose(
        fee, 0.05 * (5 * 0.4 * 0.6 + 5 * 0.42 * 0.58 + 2 * 0.30 * 0.70)
    )


def test_separate_budgets_and_no_price_cap_for_winning_side():
    vals = sp.fills([[5, 1, 1, 0.99, 4000]], [5], 5, 1, 0.02)
    np.testing.assert_allclose(vals[0], [50, 500, 1980])
    np.testing.assert_allclose(vals[2], np.array([50, 500, 1980]) / 0.99)


def test_venue_delay_applied_before_mark_and_exact_sorted_anchor(monkeypatch):
    e = dict(i=0, t0=100, anchor_price0=0.4, res=0, side=0, ld=1, rate=0, fam="f")
    rows = [
        [100, 1, 0, 0.4, 2],
        [105, 1, 0, 0.2, 20],
        [106, 1, 0, 0.6, 10],
        [135, 1, 1, 0.8, 10],
    ]
    monkeypatch.setattr(sp.uncapped, "protected", lambda: None)
    monkeypatch.setattr(sp.full_store, "market_pages", lambda _db, _cid: [rows[::-1]])
    scored = defaultdict(list)
    sp.market_events(None, scored, {"m": [e]}, lambda *a, **k: None)
    sides = scored["f"][0][1]
    assert sides[0][0, 0] == 3
    assert sides[1][0, 0] == 4
    with pytest.raises(ValueError, match="anchor"):
        sp.market_events(
            None, scored, {"m": [{**e, "anchor_price0": 0.6}]}, lambda *a, **k: None
        )


def test_cluster_seconds_and_nonchaining_window():
    def event(t, slug, family="f"):
        return dict(t0=t, event=slug, fam=family, cid=slug)

    labels = sp.cluster_labels(
        [
            event(0, "a"),
            event(120, "a"),
            event(120, "b"),
            event(121, "a"),
            event(120, "a", "g"),
        ]
    )
    assert labels[0] == labels[1] == labels[2]
    assert len({labels[0], labels[3], labels[4]}) == 3


def test_oracle_missing_marks_zero_fill_and_alternative_sides():
    def event(part, conf, p10, res, cluster, cost):
        e = dict(part=part, conf=conf, P10=p10, res=res, cluster=cluster, side=0)
        quotes = {s: np.tile([[cost], [0], [2 * cost]], (1, sp.SHAPE)) for s in (0, 1)}
        return e, quotes

    cases = [
        event("early", True, 0.8, 0, 0, 1),
        event("late", True, None, 1, 1, 1),
        event("late", False, 0.4, None, 2, 0),
    ]
    table, acc = io.BytesIO(), io.BytesIO()
    sp.aggregate("f", "all", cases, 1.25, table, acc, defaultdict(dict))
    rows = {
        (r["buyer"], r["mark"]): r
        for r in map(json.loads, table.getvalue().splitlines())
        if r["budget_usd"] == 50 and r["delay_s"] == 5
    }
    assert len(rows) == 5
    assert rows["B0", "P10"]["unmarked_filled"] == 1
    assert rows["B0", "P10"]["mean_capacity_usd"] == pytest.approx(2 / 3)
    assert rows["B0", "P10"]["profit_usd"] == 0.6
    assert rows["C1", "settlement"]["eligible"] == 1
    assert rows["C1", "settlement"]["profit_usd"] == -1
    assert rows["C2", "settlement"]["profit_usd"] == 2
    assert rows["C2", "settlement"]["filled"] == 2
    assert rows["C2", "settlement"]["clusters"] == 3
    c = json.loads(acc.getvalue().splitlines()[0])
    assert (
        c["known_true_status"],
        c["true_jumps"],
        c["true_fraction_among_classified"],
    ) == (2, 1, 0.5)
    assert c["other_valued_events"] == 1 and c["mean_loss_other_usd"] == 0
    assert sp.frontier(3, -1) == (0.25, "at_least")
    assert sp.frontier(-1, 3) == (0.75, "at_most")
    assert sp.frontier(None, 0) == (None, "missing_class")
    assert sp.frontier(-2, -3) == (None, "unreachable")
