import gzip
import json
import sqlite3

import pytest

from latency.tape_sweep import sensitivity as s


def market(**updates):
    return {
        "cid": "m",
        "fam": "economics",
        "event": "event",
        "part": "early",
        "vol": 100,
        "feeRate": 0.05,
        "op": [1, 0],
        **updates,
    }


def trade(t, q, size=10, *, buy=1, outcome=0):
    return (t, buy, outcome, q, size)


def jump(first=0, *, confirm=5, tail=()):
    return [
        trade(first, 0.25),
        trade(3530, 0.25),
        trade(3555, 0.25),
        trade(3600, 0.29),
        trade(3600 + confirm, 0.50, 40),
        trade(3611, 0.40, 40),
        *tail,
    ]


def test_three_last_prior_trades_and_one_hour_boundary():
    assert len(list(s.market_events(market(), [trade(-1, 0.80), *jump()]))) == 1
    edge = [trade(0, 0.25), trade(3520, 0.25), trade(3555, 0.25), trade(3600, 0.50)]
    assert len(list(s.market_events(market(), edge))) == 1
    assert list(s.market_events(market(), [trade(-1, 0.25), *edge[1:]])) == []
    rows = [trade(3550, 0.25), trade(3599, 0.25), trade(3600, 0.25), trade(3600, 0.5)]
    assert list(s.market_events(market(), rows)) == []


def test_trade_seen_in_time_and_after_delay():
    (event,) = s.market_events(market(), jump())
    assert event.confirmed and event.r1_fill
    assert event.r1 == pytest.approx(20 * (0.50 - 0.05 * 0.50 * 0.50))
    assert event.stale_turnover == pytest.approx(40 * (0.50 + 0.40))
    assert event.stale_profit == pytest.approx(
        40 * (1 - 0.5 - 0.05 * 0.5 * 0.5 + 1 - 0.4 - 0.05 * 0.4 * 0.6)
    )
    assert event.ceiling == pytest.approx(event.r1)
    (late,) = s.market_events(market(), jump(confirm=6))
    assert late.confirmed and late.r1 is None and late.ceiling > 0
    (sports,) = s.market_events(market(fam="esports-cs2-ml"), jump())
    assert sports.r1 == pytest.approx(20 * (1 - 0.40 - 0.05 * 0.4 * 0.6))


def test_r1_can_lose_and_future_mark_is_separate_from_confirmation():
    (back,) = s.market_events(
        market(), jump(tail=[trade(4140, 0.1), trade(4150, 0.2), trade(4160, 0.3)])
    )
    assert not back.confirmed and back.r1_fill and back.r1 < 0
    assert back.ceiling == 0 and back.stale_turnover == 0
    (no_mark,) = s.market_events(market(op=[]), jump())
    assert not no_mark.confirmed and no_mark.r1 is None
    assert s.post_price([300, 310, 320, 330, 610], [0.1, 0.2, 0.3, 0.4, 0.9], 0) == 0.3


def test_negative_move_complementary_sell_and_budget():
    inp = [trade(t, 1 - q, z, buy=0, outcome=0) for t, _, _, q, z in jump()]
    (event,) = s.market_events(market(op=[0, 1]), inp)
    assert event.confirmed and event.r1_fill and event.r1 > 0
    pnl, filled = s.simulate([trade(0, 0.5, 1000, buy=0, outcome=0)], 1, 0.5, 0.8, 0.05)
    assert filled and pnl == pytest.approx(100 * (0.3 - 0.05 * 0.5 * 0.5))
    assert s.simulate([trade(0, 0.5, 1000, buy=1, outcome=0)], 1, 0.5, 0.8, 0.05) == (
        0,
        False,
    )


def test_clustering_signed_scaling_and_skipped_selection():
    ev = s.Event("shared", "early", True, stale_profit=400, r1=20, r1_fill=True)
    loser = s.Event("shared", "late", False, r1=-40, r1_fill=True)
    uni = {"markets": 100, "sample_markets": 1, "volume": 1500, "sample_volume": 100}
    row = s.family_summary([market()], uni, [ev, loser])
    assert row["r1_filled_clusters"] == 1 and row["r1_total_ci90"] == [-20, -20]
    assert row["weekly_usd"]["r1"]["family_per_week_volume_scaled"] == pytest.approx(
        -20 * 15 / s.WEEKS
    )
    assert row["weekly_usd"]["stale_profit"]["sample_per_week"] == pytest.approx(
        400 / s.WEEKS
    )
    assert (
        not row["passes_audit_checks"]
        and row["r1_largest_absolute_cluster_share"] is None
    )
    with pytest.raises(ValueError, match="sample volume"):
        s.family_summary([market(vol=15)], uni, [])


def test_report_round_trip_order_identity_omission_and_partial_input(tmp_path):
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE markets(cid, n, done, cursor); CREATE TABLE pages(cid, page, data);"
    )
    rows = [trade(0, 0.25), trade(3530, 0.24), trade(3530, 0.26), *jump()[3:]]
    newest = [[*r, "never-include-this-tag"] for r in reversed(rows)]
    db.execute("INSERT INTO markets VALUES('m', ?, 1, NULL)", (len(rows),))
    for i, part in enumerate([newest[:3], newest[3:]]):
        db.execute(
            "INSERT INTO pages VALUES('m', ?, ?)",
            (i, gzip.compress(json.dumps(part).encode())),
        )
    assert s.read_rows(db, "m") == [list(r) for r in rows]
    u = {
        "families": {
            "economics": {
                "markets": 10,
                "volume": 1000,
                "sample_volume": 100,
                "sample_markets": 1,
            }
        }
    }
    calls = []
    result = s.write_report(db, [market()], u, tmp_path, lambda: calls.append(True))
    assert len(calls) == 2 and result["economics"]["events"] == 1
    md = (tmp_path / "sensitivity.md").read_text()
    out = (tmp_path / "sensitivity.json").read_text()
    assert (
        "Не записано заранее" in md
        and "отсутствует половина" in md
        and "R1 семейства" in md
    )
    assert (
        "never-include-this-tag" not in md + out
        and json.loads(out)["families"] == result
    )
    db.execute("UPDATE markets SET done=0, cursor='unclosed'")
    with pytest.raises(ValueError, match="incomplete"):
        s.write_report(db, [market()], u, tmp_path)
    assert (tmp_path / "sensitivity.json").read_text() == out
    db.close()
