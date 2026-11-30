import gzip
import json

import pytest

from latency.nhl.replay import (
    DECISION,
    S,
    Scorer,
    daily_text,
    replay_game,
    risk_timeline,
    stage_report,
)
from pmlab.fees import fee_per_share


META = dict(
    market_id="market1",
    game_id="game1",
    tokens={"a": "A", "b": "B"},
    qualifying=True,
    start_ms=1796083200000,
    fee_rate=0.05,
    delay_s=1,
)


def row(t, kind, **values):
    return dict(kind=kind, received_ns=round(t * S), **values)


def frame(t, data):
    data = dict(data, timestamp=str(round(t * 1000) - 5))
    return row(t, "frame", payload=data)


def book(t, bids, asks, token="A"):
    def pack(items):
        return [dict(price=str(p), size=str(q)) for p, q in items]

    return frame(
        t, dict(event_type="book", asset_id=token, bids=pack(bids), asks=pack(asks))
    )


def quotes(t, bid, ask):
    return book(t, [(bid, 100)], [(ask, 100)])


def check(t, bid, ask):
    return frame(
        t,
        dict(
            event_type="best_bid_ask",
            asset_id="A",
            best_bid=str(bid),
            best_ask=str(ask),
        ),
    )


def changes(t, *updates):
    return frame(
        t,
        dict(
            event_type="price_change",
            price_changes=[
                dict(asset_id=token, side=side, price=str(p), size=str(q))
                for token, side, p, q in updates
            ],
        ),
    )


def resolve(t, token):
    return row(t, "resolution", winning_asset_id=token)


def sample():
    return [
        quotes(0, 0.45, 0.47),
        quotes(43, 0.46, 0.48),
        quotes(45, 0.50, 0.52),
        check(45, 0.50, 0.52),
        book(51, [(0.50, 100)], [(0.52, 2), (0.53, 3), (0.54, 100)]),
        quotes(51.001, 0.70, 0.72),
        quotes(645, 0.79, 0.81),
        book(646, [(0.80, 1), (0.75, 1)], [(0.82, 100)]),
        resolve(800, "A"),
    ]


def test_paid_only_shown_asks_then_bids_with_residual_settlement():
    g = replay_game(META, sample())
    e = g["events"][0]
    assert (
        len(g["events"]) == 2
    )  # The new price late in the game starts a distinct signal.
    assert (
        e["t0_ns"] == 43 * S
        and e["det_ns"] == 45 * S
        and e["primary"]
        and e["bbo_match"]
    )
    c = e["cells"][DECISION]
    assert c["shares"] == 5
    assert c["cost"] == pytest.approx(2 * 0.52 + 3 * 0.53)
    fee = 2 * fee_per_share(0.52, 0.05) + 3 * fee_per_share(0.53, 0.05)
    assert c["fee"] == pytest.approx(fee)
    basis = c["cost"] + fee
    sale = 0.80 + 0.75 - fee_per_share(0.80, 0.05) - fee_per_share(0.75, 0.05)
    assert c["net_mid"] == pytest.approx(5 * 0.80 - basis)
    assert c["net_exit"] == pytest.approx(sale + 3 - basis)
    assert c["net_hold"] == pytest.approx(5 - basis)
    assert sum(x[1] for x in c["realizations"]) == pytest.approx(c["net_exit"])
    assert g["lag_ms"] == [(5, 8)]
    assert len(e["cells"]) == len(e["fade"]) == 10


def test_down_uses_complement_and_market_rate_with_execution_at_same_stamp():
    seq = [
        quotes(0, 0.59, 0.61),
        quotes(50, 0.54, 0.56),
        changes(
            56, ("A", "BUY", 0.54, 0), ("A", "BUY", 0.53, 2), ("B", "BUY", 0.8, 300)
        ),
        resolve(57, "B"),
    ]
    c = replay_game(dict(META, fee_rate=0), seq)["events"][0]["cells"][DECISION]
    assert c["cost"] == pytest.approx(0.47 * 2)
    assert c["shares"] == 2 and c["fee"] == 0 and c["exit"] == "settled"
    assert (
        c["net_mid"] == c["net_exit"] == c["net_hold"] == pytest.approx(2 * (1 - 0.47))
    )


def test_partial_and_full_fills_do_not_use_future_price():
    seq = [
        quotes(0, 0.39, 0.41),
        quotes(50, 0.45, 0.47),
        quotes(55, 0.60, 0.62),
        quotes(56.01, 0.45, 0.47),
        row(700, "heartbeat"),
    ]
    e = replay_game(META, seq)["events"][0]
    assert e["cells"][DECISION]["entry"] == "empty"
    assert e["cells"]["2/50"]["entry"] == "filled"
    assert e["cells"]["10/50"]["entry"] == "filled"


def test_gap_censors_orders_until_new_full_snapshot_and_quiet_period():
    seq = [
        quotes(0, 0.4, 0.42),
        quotes(45, 0.45, 0.47),
        row(49, "heartbeat"),
        row(61, "gap", since_ns=49 * S),
        row(62, "connect"),
        changes(63, ("A", "SELL", 0.42, 100)),
        quotes(65, 0.4, 0.42),
        quotes(90, 0.5, 0.52),
    ]
    e = replay_game(META, seq)["events"]
    assert len(e) == 1 and e[0]["cells"][DECISION]["entry"] == "gap"
    assert e[0]["cells"]["1/50"]["entry"] == "filled"
    assert replay_game(META, seq)["gaps"] == 1


def test_exit_gap_never_books_a_profit_using_later_resolution():
    data = sample()[:6] + [
        row(644, "heartbeat"),
        row(650, "gap", since_ns=644 * S),
        resolve(651, "A"),
    ]
    c = replay_game(META, data)["events"][0]["cells"][DECISION]
    assert c["exit"] == "gap" and c["net_mid"] is None and c["net_exit"] is None
    assert c["net_hold"] > 0 and c["realizations"] == []


@pytest.mark.parametrize(
    "at,direction,primary", [(40, 1, True), (39, 1, False), (3000, -1, False)]
)
def test_hour_sample_uses_first_cent_move_not_detection(at, direction, primary):
    base = 0.5
    seq = [
        quotes(at - 36, base - 0.01, base + 0.01),
        quotes(at, base - 0.01 + 0.011 * direction, base + 0.01 + 0.011 * direction),
        quotes(at + 1, base - 0.01 + 0.06 * direction, base + 0.01 + 0.06 * direction),
    ]
    e = replay_game(META, seq)["events"][0]
    assert (e["t0_ns"], e["primary"], e["direction"]) == (at * S, primary, direction)


def test_refractory_including_bbo_updates_and_no_lookahead_before_close():
    seq = [
        quotes(0, 0.3, 0.32),
        quotes(42, 0.4, 0.42),
        check(42, 0.4, 0.44),
        quotes(81, 0.50, 0.52),
        resolve(85, "A"),
    ]
    events = replay_game(META, seq)["events"]
    assert len(events) == 1 and events[0]["bbo_match"] is False
    seq = [
        quotes(0, 0.4, 0.42),
        quotes(42, 0.47, 0.49),
        resolve(48, "A"),
        row(49, "heartbeat"),
    ]
    assert replay_game(META, seq)["events"][0]["cells"][DECISION]["entry"] == "resolved"


def test_zero_quiet_warmup_or_large_spread_precludes_signal():
    for seq in (
        [quotes(10, 0.4, 0.42), quotes(44, 0.46, 0.48)],
        [quotes(0, 0.4, 0.42), quotes(20, 0.46, 0.48), quotes(40, 0.55, 0.57)],
        [quotes(0, 0.4, 0.47), quotes(41, 0.55, 0.56)],
        [quotes(0, 0.4, 0.42), quotes(41, 0.55, 0.72)],
    ):
        assert replay_game(META, seq)["events"] == []


def fake_game(i, at, pnl=0, fills=1):
    return dict(
        market_id=f"m{i}",
        game_id=f"g{i}",
        resolution_ns=at + 1000,
        events=[
            dict(
                primary=True,
                det_ns=at + i,
                cells={
                    DECISION: dict(
                        entry="filled",
                        entry_ns=at + i + 1,
                        realizations=[(at + i + 2, pnl)],
                    )
                },
            )
            for i in range(fills)
        ],
    )


def test_cross_game_stops_exclude_later_fills_and_preserve_open_cash():
    a = fake_game(1, 0, -150)
    b = fake_game(2, 0, 10)
    c = fake_game(3, 7, 1000)
    risk, accepted = risk_timeline([c, b, a])
    assert risk["filled"] == 2 and risk["net_usd"] == -140 and risk["stop_ns"] == 2
    assert len(accepted) == 2 and risk["stop_reason"] == "бумажный убыток 150 USD"
    risk, _ = risk_timeline([fake_game(i, 100 * i) for i in range(160)])
    assert risk["games"] == 40 and risk["stop_reason"] == "40 завершённых игр"
    risk, _ = risk_timeline([fake_game(1, 0, fills=161)])
    assert risk["filled"] == 150 and risk["stop_reason"] == "150 исполнений"


def test_write_live_cache_only_after_member_closes_and_keep_result_across_runs(
    tmp_path,
):
    path = tmp_path / "games" / "one"
    tape = path / "tape"
    tape.mkdir(parents=True)
    (path / "market.json").write_text(json.dumps(META))

    def dump(name, rows):
        with gzip.open(tape / name, "wt") as out:
            out.write("".join(json.dumps(x) + "\n" for x in rows))

    rows = sample()
    dump("1000.jsonl.gz", rows[:5])
    scorer = Scorer(tmp_path)
    assert scorer.update()["games_recorded"] == 0
    dump("2000.jsonl.gz", rows[5:])
    assert scorer.update()["decision"]["filled"] == 1
    (path / "resolution.json").write_text("{}")
    result = scorer.update()
    assert (
        result["games_finished"] == 1 and result["receive_minus_venue"]["p95_ms"] == 5
    )
    assert Scorer(tmp_path).collect() == scorer.collect()
    assert json.loads((tmp_path / "decision.json").read_text())[
        "net_usd"
    ] == pytest.approx(result["decision"]["net_exit"]["total_usd"])
    assert daily_text("2026-12-01", result) == daily_text("2026-12-01", scorer.update())
    bad = path / "tape" / "3000.jsonl.gz"
    bad.write_bytes(b"broken")
    failed = scorer.update()
    risk = json.loads((tmp_path / "decision.json").read_text())
    assert (
        risk["requires_review"]
        and failed["read_errors"]
        and failed["verdict"] == "INCONCLUSIVE"
    )


def test_warmup_fixture_never_contributes_and_unknown_not_reported_as_zero_profit():
    g = replay_game(dict(META, qualifying=False), sample())
    assert stage_report([g])["games_recorded"] == 0
    unresolved = replay_game(META, sample()[:5])
    d = stage_report([g, unresolved])
    assert d["decision"]["filled"] == 1 and d["decision"]["net_exit"]["valued"] == 0
    assert d["verdict"] == "INCONCLUSIVE" and "— (0)" in daily_text("2026-12-01", d)


def test_ten_minute_exit_crosses_hour_without_using_post_deadline_data():
    seq = [
        quotes(2940, 0.4, 0.42),
        quotes(2999, 0.41, 0.43),
        quotes(3002, 0.48, 0.50),
        quotes(3008, 0.49, 0.51),
        quotes(3602, 0.6, 0.62),
        quotes(3603, 0.65, 0.67),
        quotes(3603.01, 0.1, 0.12),
        resolve(3700, "B"),
    ]
    c = replay_game(META, seq)["events"][0]
    assert c["primary"] and c["t0_ns"] == 2999 * S
    cell = c["cells"][DECISION]
    assert cell["net_mid"] < cell["net_exit"]
    assert cell["net_hold"] < 0 < cell["net_exit"]
    assert cell["net_exit"] == pytest.approx(
        cell["shares"] * (0.65 - fee_per_share(0.65, 0.05)) - cell["cost"] - cell["fee"]
    )


def test_overlapping_game_with_unclosed_minute_can_change_loss_stop():
    early = fake_game(1, 300, -150)
    slow = fake_game(2, 100, 100)
    # Millisecond values are immaterial; the shared clock is nanoseconds.
    risk, _ = risk_timeline([early], through_ns=90)
    assert not risk["stop"] and risk["filled"] == 0
    risk, _ = risk_timeline([early, slow], through_ns=305)
    assert not risk["stop"] and risk["net_usd"] == -50


def test_daily_score_contains_counterfactual_for_both_filled_and_empty():
    result = stage_report([replay_game(META, sample())])
    full = result["assumed_full_mid_at_entry_limit"]
    assert full["filled"]["priced"] == 2 and full["empty"]["priced"] == 0
    seq = [
        quotes(0, 0.39, 0.41),
        quotes(50, 0.45, 0.47),
        quotes(55, 0.60, 0.62),
        row(700, "heartbeat"),
        resolve(710, "A"),
    ]
    full = stage_report([replay_game(META, seq)])["assumed_full_mid_at_entry_limit"]
    assert full["empty"]["priced"] == 1 and full["empty"]["total_usd"] > 0


def test_watch_daily_publication_is_once_after_noon_and_retries_without_network(
    tmp_path, monkeypatch
):
    from datetime import UTC, datetime
    from latency.nhl import replay

    publications = []

    def publish(data, day, rep):
        publications.append((day, rep["games_recorded"]))
        (data / "published").mkdir(exist_ok=True)
        (data / "published" / day).write_text("done")

    monkeypatch.setattr(replay, "publish_daily", publish)
    for hour in (11, 12, 13):
        ts = datetime(2026, 12, 2, hour, tzinfo=UTC).timestamp()
        monkeypatch.setattr(replay.time, "time", lambda: ts)
        replay.Scorer(tmp_path).update(publish=True)
        assert len(publications) == int(hour >= 12)
    assert publications == [("2026-12-01", 0)]


def test_foreign_resolution_does_not_close_this_market():
    seq = [
        quotes(0, 0.4, 0.42),
        quotes(50, 0.48, 0.50),
        frame(
            54, dict(event_type="market_resolved", market="other", winning_asset_id="C")
        ),
        row(60, "heartbeat"),
    ]
    e = replay_game(dict(META, condition_id="ours"), seq)
    assert (
        e["resolution_ns"] is None
        and e["events"][0]["cells"][DECISION]["entry"] == "filled"
    )


def test_ntp_subset_keeps_registered_risk_and_excludes_bad_clocks():
    from latency.clock_quality import ClockSeries
    from latency.test_clock_quality import sample as ntp_sample

    g = replay_game(META, sample())
    within = ClockSeries(
        [ntp_sample(0, 19), ntp_sample(599000, 18), ntp_sample(800000, 19)]
    )
    over = ClockSeries(
        [ntp_sample(0, 19), ntp_sample(599000, 21), ntp_sample(800000, 19)]
    )
    good = stage_report([g], clock=within)
    bad = stage_report([g], clock=over)
    assert good["risk"] == bad["risk"]
    assert good["clock_quality"]["clean_exit"] == good["decision"]["net_exit"]
    assert (
        bad["clock_quality"]["over"] == bad["decision"]["filled"] > 0
        and bad["clock_quality"]["clean_exit"]["valued"] == 0
    )


def test_latency_counts_both_game_assets_and_skips_global_broadcasts():
    from latency.nhl.replay import Replay

    runner = Replay(dict(META, condition_id="ours"))
    runner.frame(
        {"event_type": "new_market", "market": "other", "timestamp": "1"}, 6 * S
    )
    runner.frame(
        {
            "event_type": "market_resolved",
            "market": "other",
            "winning_asset_id": "A",
            "timestamp": "1",
        },
        6 * S,
    )
    runner.frame(
        {
            "event_type": "price_change",
            "price_changes": [{"asset_id": "foreign"}],
            "timestamp": "1",
        },
        6 * S,
    )
    for token in ("A", "B"):
        runner.frame(book(6, [(0.4, 1)], [(0.5, 1)], token)["payload"], 6 * S)
    runner.frame(
        {"event_type": "last_trade_price", "asset_id": "B", "timestamp": "5995"}, 6 * S
    )
    runner.frame(changes(6, ("A", "BUY", 0.4, 2))["payload"], 6 * S)
    assert runner.winner is None
    assert runner.lag_ms == {5: 4}
