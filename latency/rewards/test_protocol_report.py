import pytest

from latency.rewards.formula import evaluate, maker_score
from latency.rewards.protocol_report import Market, classify, multi_rate


def book(bids, asks):
    return dict(tick_size="0.01", bids=bids, asks=asks)


def test_score_uses_canonical_size_once_and_includes_own_quotes_in_midpoint():
    yes = book([[0.48, 60], [0.47, 100]], [[0.52, 10], [0.53, 300]])
    no = book([[0.48, 10], [0.47, 300]], [[0.52, 60], [0.53, 100]])
    v = evaluate(yes, no, 50, 4)
    q1 = 60 * 0.25 + 100 * 0.0625
    q2 = 300 * 0.0625
    assert v["competitor"] == pytest.approx(q2 + (q1 - q2) / 3)
    assert v["one_maker_share"] == pytest.approx(12.5 / (12.5 + q2))
    assert v["capital"] == 48
    assert v["share"] == pytest.approx(12.5 / (12.5 + v["competitor"]))


def test_no_reward_at_band_boundary_and_quality():
    yes = book([[0.48, 2]], [[0.52, 2]])
    assert evaluate(yes, yes, 2, 2)["share"] == 0
    with pytest.raises(ValueError, match="mirror_mismatch"):
        evaluate(yes, book([[0.47, 2]], [[0.52, 2]]), 2, 5)
    assert maker_score(100, 1, False) == 1
    assert maker_score(100, 1, True) == pytest.approx(100 / 3)


def test_first_daily_capital_gate_and_incomplete_trade_minutes():
    m = Market()
    cfg = dict(total_daily_rate=20, rewards_min_size=250, rewards_max_spread=8)
    meta = dict(
        tokens=["a", "b"],
        outcomes=["Yes", "No"],
        tags=["sports", "mlb"],
        sportsMarketType="moneyline",
    )
    b = book([[0.49, 1]], [[0.51, 1]])
    for tick, size in ((0, 250), (1, 5), (1440, 5)):
        m.observe(
            dict(cfg, rewards_min_size=size),
            meta,
            {"a": b, "b": b},
            tick * 60_000 + 345,
            tick,
        )
    r = m.result("x", 1441, {}, set())
    assert (
        r["public_trades_observed"] is None
        and r["valid"] == 3
        and r["affordable_valid"] == 1
    )
    assert r["gross_usd_per_day_over_window"] == pytest.approx(20 / 1441)
    assert classify(dict(meta, question="Ornn pricing")) == "ornn-gpu"
    assert r["family"] == "mlb-ml"


def test_multi_dated_configs_and_missing():
    conf = dict(
        rewards_config=[
            dict(start_date="1970-01-01", end_date="1970-01-02", rate_per_day=19),
            dict(start_date="1970-01-03", end_date="2500-01-01", rate_per_day=35),
        ]
    )
    assert multi_rate(conf, 0) == 19 and multi_rate(conf, 2880) == 35


def test_moving_pagination_preserves_unique_rows_and_marks_conflicting_rates(tmp_path):
    import json
    import zstandard
    from latency.rewards.protocol_report import snapshot

    a = dict(
        condition_id="a", total_daily_rate=20, rewards_min_size=5, rewards_max_spread=3
    )
    b = dict(a, condition_id="b")
    rows = [
        dict(type="current", configs=[a, b]),
        dict(type="current", configs=[a, dict(b, total_daily_rate=25)]),
        dict(type="end", minute=9, repeated_ids=2, universe_closed=True),
    ]
    p = tmp_path / "slot.zst"
    p.write_bytes(
        zstandard.ZstdCompressor().compress("\n".join(map(json.dumps, rows)).encode())
    )
    configs, _, _, _, end = snapshot(p, 9)
    assert list(configs) == ["a"] and end["conflicting_config_ids"] == 1
