from decimal import Decimal as D

import pytest

from .engine import Engine, NS

BASE = 1_796_094_000 * NS
CELL = "1000|0.995|conservative"
EST = "1000|0.995|estimated_cancels"


def row(kind, sec, cid="m", **kw):
    return dict(kind=kind, recv_ns=BASE + round(sec * NS), condition_id=cid, **kw)


def market(cid="m", tick=".001", lag=0):
    return row(
        "market",
        0,
        cid,
        sport="tennis",
        game_start_ms=BASE // 1_000_000 - 3600000 + lag,
        tokens=[cid + "A", cid + "B"],
        event_id=cid + "game",
        tick_size=tick,
    )


def book(s, token="mA", bids=None, asks=None):
    return row(
        "book",
        s,
        token[:-1],
        asset_id=token,
        bids=bids if bids is not None else [[".980", "40"], [".995", "10"]],
        asks=asks if asks is not None else [[".999", "100"]],
    )


def seeds(cid="m", tick=".001", lag=0):
    return [
        market(cid, tick, lag),
        book(0, cid + "A"),
        book(0, cid + "B", [[".001", "100"]], [[".005", "10"]]),
    ]


def delta(s, p, q, token="mA", **kw):
    return row(
        "price_change", s, token[:-1], asset_id=token, side="BUY", price=p, size=q, **kw
    )


def trade(s, p, q, token="mA", side="SELL", **kw):
    return row(
        "last_trade_price",
        s,
        token[:-1],
        asset_id=token,
        side=side,
        price=p,
        size=q,
        **kw,
    )


def enter(engine):
    engine.process_segment(
        "seed", seeds() + [delta(250, ".98", "40")], end_ns=BASE + 301 * NS
    )


def test_hold_then_one_second_then_queue_order_and_complement_dedup(tmp_path):
    p = tmp_path / "paper.db"
    with Engine(p) as eng:
        enter(eng)
        assert eng.summary()["alive_signals"] == 1 and len(eng.ms["m"]["orders"]) == 8
        assert eng.ms["m"]["orders"][CELL]["initial_ahead"] == "10"
        prices = [
            trade(301, ".994", "20"),
            trade(302, ".994", "7"),
            trade(302.2, ".006", "7", "mB", "BUY"),
            trade(303, ".995", "8"),
        ]
        assert eng.process_segment("p", iter(prices))
        assert not eng.process_segment("p", iter(prices))
        o = eng.ms["m"]["orders"][CELL]
        assert D(o["filled"]) == 5 and o["first_fill"] == BASE + 303 * NS
        assert all(
            D(o["filled"]) == 0
            for c, o in eng.ms["m"]["orders"].items()
            if "0.990" in c
        )
        assert eng.watched() == ["m"]
    with Engine(p) as eng:
        eng.process_segment("p", iter(prices))
        eng.process_segment(
            "res",
            [
                row(
                    "settlement",
                    310,
                    winner_token="mB",
                    closed_ms=(BASE + 308 * NS) // 1_000_000,
                )
            ],
        )
        x = eng.summary()["cells"][CELL]
        assert x["losses"] == 1 and D(x["settled_net_usd"]) == D("-4.975")
        assert D(x["free_cash_floor_usd"]) == D("995.025")
        assert eng.watched() == [] and x["filled_capital_return_seconds"]["median"] == 9
        ex = next(i for i in eng.loss_exhibits() if i["cell"] == CELL)
        assert any(
            record["kind"] == "eligible_print"
            and record["segment"] == "p"
            and D(record["fill"]) == 5
            for record in ex["evidence"]
        )
        assert any(
            record["kind"] == "placed" and record["bids_top"]
            for record in ex["evidence"]
        )


def test_go_live_only_on_300s_and_liveness(tmp_path):
    with Engine(tmp_path / "x") as e:
        e.process_segment("a", seeds() + [row("heartbeat", 300)])
        e.process_segment("b", [row("heartbeat", 302)])
        assert e.summary()["stale_signals"] == 1 and not e.ms["m"]["orders"]
    with Engine(tmp_path / "y") as e:
        seq = seeds(lag=330000) + [delta(280, ".98", "40"), row("heartbeat", 330.1)]
        e.process_segment("1", seq)
        assert e.ms["m"]["q"] == BASE + 330 * NS and not e.ms["m"]["orders"]
        e.process_segment("2", [row("heartbeat", 331.1)])
        assert e.ms["m"]["orders"][CELL]["placed"] == BASE + 331 * NS


def test_crossed_hold_resets_and_failure_priority(tmp_path):
    with Engine(tmp_path / "x") as e:
        events = seeds(tick=".01") + [
            delta(270, ".98", "40", "mB"),
            delta(280, ".98", "0", "mB"),
            book(560, asks=[[".990", "60"]]),
            row("heartbeat", 582),
        ]
        e.process_segment("0", events)
        assert e.ms["m"]["q"] == BASE + 580 * NS and not e.ms["m"]["left_open"]
        assert e.ms["m"]["skips"][CELL] == "tick"
        assert e.ms["m"]["skips"]["1000|0.990|conservative"] in (
            "unknown_inconsistent_book",
            "cross",
        )


def test_estimated_declines_wait_and_do_not_double_count_or_retrofill(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "x",
            [
                delta(302, ".995", "2"),
                trade(302.1, ".995", "5"),
                row("heartbeat", 303.2),
            ],
        )
        assert D(e.ms["m"]["orders"][EST]["ahead"]) == 2
        assert D(e.ms["m"]["orders"][EST]["filled"]) == 0
        e.process_segment("z", [trade(304, ".995", "4")])
        assert D(e.ms["m"]["orders"][EST]["filled"]) == 2
        assert D(e.ms["m"]["orders"][CELL]["filled"]) == 0


def test_grace_only_for_bid_drop_and_six_hours_lock(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "tail",
            [
                book(305, bids=[[".949", "5"]]),
                trade(306, ".99", "12"),
                trade(306.001, ".99", "10"),
            ],
        )
        o = e.ms["m"]["orders"][CELL]
        assert o["end"] == BASE + 306 * NS and D(o["filled"]) == 2
        e.process_segment(
            "resolved", [row("market_resolved", 310, winning_asset_id="mA")]
        )
        assert e.ms["m"]["orders"][CELL]["settled_ns"] is None
        e.process_segment("fallback", [row("heartbeat", 21900.1)])
        assert e.ms["m"]["orders"][CELL]["settled_ns"] is None
        e.process_segment(
            "gamma",
            [
                row(
                    "settlement",
                    21901,
                    winner_token="mA",
                    closed_ms=(BASE + 310 * NS) // 1_000_000,
                )
            ],
        )
        assert e.ms["m"]["orders"][CELL]["settled_ns"] == BASE + 21901 * NS
        assert D(e.summary()["cells"][CELL]["settled_net_usd"]) == D(".010")


def test_gap_suppresses_unknown_positions_and_inactive_hold(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "g",
            [
                trade(302, ".99", "12"),
                row("gap", 320, reason="disconnected", since_ns=BASE + 303 * NS),
                trade(321, ".99", "99"),
                row(
                    "settlement",
                    325,
                    winner_token="mB",
                    closed_ms=(BASE + 325 * NS) // 1_000_000,
                ),
            ],
        )
        o = e.ms["m"]["orders"][CELL]
        assert o["unknown"] and D(o["filled"]) == 2
        assert D(o["net"]) == D("-1.990") and D(o["cash_release_floor"]) < D(".01")
    with Engine(tmp_path / "y") as e:
        e.process_segment(
            "t",
            seeds()
            + [
                delta(250, ".98", "40"),
                row("gap", 400, reason="outage", since_ns=BASE + 270 * NS),
            ],
        )
        assert not e.ms["m"]["q"]


def test_stream_failure_rolls_back_and_replay_cannot_mutate(tmp_path):
    with Engine(tmp_path / "x") as e:

        def broken():
            yield from seeds()
            raise ValueError("bad segment footer")

        with pytest.raises(ValueError, match="footer"):
            e.process_segment("1", broken())
        assert not e.ms
        e.process_segment("1", seeds())
        with pytest.raises(ValueError, match="identity"):
            e.process_segment("1", seeds(tick=".01"))
        assert e.ms["m"]["tick"] == 10
        with pytest.raises(ValueError, match="order"):
            e.process_segment("2", [row("heartbeat", -2)])
        assert e.db.execute("SELECT COUNT(*) FROM segments").fetchone() == (1,)


def test_accounts_are_separate_and_ties_have_deterministic_priority(tmp_path):
    with Engine(tmp_path / "x") as e:
        ms = [f"m{i:02}" for i in range(21)]
        initial = [r for m in reversed(ms) for r in seeds(m)]
        e.process_segment(
            "all",
            initial + [delta(250, ".98", "40", m + "A") for m in ms],
            end_ns=BASE + 302 * NS,
        )
        states = e.summary()["cells"]
        assert (
            states[CELL]["orders"] == 20
            and states["5000|0.995|conservative"]["orders"] == 21
        )
        assert e.ms["m20"]["skips"][CELL] == "capital" and e.ms["m00"]["orders"][CELL]
        assert states[CELL]["peak_committed_usd"] == "1000"


def test_two_identical_sizes_on_same_transaction_but_distinct_trade_ids(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "m",
            [
                trade(
                    302, ".99", "7", venue_ms=20, trade_id="1", transaction_hash="tx"
                ),
                trade(
                    302.1, ".99", "7", venue_ms=20, trade_id="2", transaction_hash="tx"
                ),
                trade(
                    302.2, ".99", "7", venue_ms=20, trade_id="2", transaction_hash="tx"
                ),
            ],
        )
        assert D(e.ms["m"]["orders"][CELL]["filled"]) == 4


def test_frozen_later_uses_any_print_and_left_open_is_immutable(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "z", [trade(920, ".6", "9", side="BUY"), book(930, bids=[[".94", "2"]])]
        )
        assert e.summary()["cells"][CELL]["frozen_later"] == 1
        assert e.summary()["left_open_signals"] == 1


def test_partial_fields_fail_closed_and_full_snapshot_handles_empty_ask(tmp_path):
    with Engine(tmp_path / "x") as e:
        rows = seeds()
        rows[1]["asks"] = []
        e.process_segment(
            "1", rows + [delta(250, ".98", "40", best_ask="1")], end_ns=BASE + 301 * NS
        )
        assert CELL in e.ms["m"]["orders"]
        partial = trade(302, ".99", "0")
        del partial["size"]
        e.process_segment("2", [partial])
        assert e.ms["m"]["orders"][CELL]["unknown"]
    with Engine(tmp_path / "y") as e:
        e.process_segment(
            "1",
            seeds() + [delta(250, ".98", "40"), row("tick_size_change", 300.5)],
            end_ns=BASE + 302 * NS,
        )
        assert e.ms["m"]["skips"][CELL] == "unknown_book_or_tick"


def test_delayed_official_closed_time_excludes_subsequent_fills(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "1",
            [
                trade(302, ".99", "12"),
                trade(304, ".99", "7"),
                row("market_resolved", 305, winning_asset_id="mB"),
            ],
        )
        assert D(e.ms["m"]["orders"][CELL]["filled"]) == 9
        e.process_segment(
            "2",
            [
                row(
                    "settlement",
                    320,
                    winner_token="mB",
                    closed_ms=(BASE + 303 * NS) // 1_000_000,
                )
            ],
        )
        o = e.ms["m"]["orders"][CELL]
        assert D(o["filled"]) == 2 and D(o["net"]) == D("-1.990")
        assert e.summary()["cells"][CELL]["losses"] == 1


def test_stale_snapshot_replays_newer_deltas_and_ignores_older_level(tmp_path):
    with Engine(tmp_path / "q") as e:
        st = seeds()
        st[1]["venue_ms"] = 100
        e.process_segment(
            "m",
            st
            + [
                delta(10, ".995", "31", venue_ms=300),
                delta(11, ".98", "2", venue_ms=225),
                {**book(12), "venue_ms": 250},
                delta(13, ".995", "99", venue_ms=201),
            ],
        )
        b = e.ms["m"]["books"]["mA"]
        assert b["ready"] and D(b["bids"]["9950"]) == 31 and D(b["bids"]["9800"]) == 40


def test_hash_compatible_with_first_live_segments(tmp_path):
    from hashlib import sha256
    from .engine import encoded

    rows = seeds()
    with Engine(tmp_path / "x") as e:
        e.process_segment("a", iter(rows))
        sha = e.db.execute("select sha from segments where id='a'").fetchone()[0]
        assert sha == sha256(encoded([rows, None]).encode()).hexdigest()


def test_closed_or_contradictory_after_observation_cannot_credit_cash(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "1",
            [
                trade(303, ".99", "12"),
                row("market_resolved", 304, winning_asset_id="mA"),
                row(
                    "settlement",
                    305,
                    winner_token=None,
                    closed_ms=(BASE + 304 * NS) // 1_000_000,
                ),
                row(
                    "settlement",
                    306,
                    winner_token="mB",
                    closed_ms=(BASE + 304 * NS) // 1_000_000,
                ),
            ],
        )
        assert (
            e.ms["m"]["outcome_conflict"]
            and e.ms["m"]["orders"][CELL]["settled_ns"] is None
        )
        assert e.summary()["cells"][CELL]["settlement_incomplete"] == 1


def test_expensive_duplicate_is_irrelevant_and_valid_print_survives(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "prints",
            [
                trade(302, ".999", "4", venue_ms=100),
                trade(302.2, ".999", "4", venue_ms=100),
                trade(303, ".995", "30", venue_ms=101),
            ],
        )
        o = e.ms["m"]["orders"][CELL]
        assert D(o["filled"]) == 20 and not o["unknown"] and o["state"] == "open"
        assert e.summary()["cells"][CELL]["ambiguous_prints"] == 0


def test_indistinguishable_eligible_copy_preserves_confirmed_queue_and_future_fills(
    tmp_path,
):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "prints",
            [
                trade(302, ".995", "4", venue_ms=100),
                trade(302.1, ".995", "4", venue_ms=100),
                trade(302.2, ".005", "4", token="mB", side="BUY", venue_ms=100),
                trade(303, ".995", "30", venue_ms=101),
                row(
                    "settlement",
                    310,
                    winner_token="mB",
                    closed_ms=(BASE + 310 * NS) // 1_000_000,
                ),
            ],
        )
        o = e.ms["m"]["orders"][CELL]
        assert D(o["filled"]) == 24 and D(o["possible_fill_upper"]) == 28
        assert o["uncertain_prints"] == 1 and D(o["net"]) == -D(".995") * 24
        assert (
            D(e.summary()["cells"][CELL]["free_cash_floor_usd"])
            == 1000 - D(".995") * 28
        )
        other = e.ms["m"]["orders"]["1000|0.990|conservative"]
        assert not other["unknown"]


def test_official_and_local_capital_clocks_remain_separate(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        e.process_segment(
            "res",
            [
                trade(303, ".995", "30"),
                row(
                    "settlement",
                    914,
                    winner_token="mA",
                    closed_ms=(BASE + 314 * NS) // 1_000_000,
                ),
            ],
        )
        s = e.summary()["cells"][CELL]
        assert s["official_close_minus_placement_seconds"]["median"] == 13
        assert s["observed_capital_release_minus_placement_seconds"]["median"] == 613
        assert s["filled_capital_return_seconds"]["median"] == 613


def test_snapshot_tick_beats_gamma_and_two_tokens_can_conflict(tmp_path):
    with Engine(tmp_path / "fine") as e:
        rows = seeds(tick=".01")
        rows[1]["tick_size"] = rows[2]["tick_size"] = ".001"
        e.process_segment("s", rows + [delta(250, ".98", "40")], end_ns=BASE + 301 * NS)
        assert CELL in e.ms["m"]["orders"] and e.ms["m"]["tick"] == 10
    with Engine(tmp_path / "disagree") as e:
        rows = seeds(tick=".01")
        rows[1]["tick_size"], rows[2]["tick_size"] = ".001", ".01"
        e.process_segment("s", rows + [delta(250, ".98", "40")], end_ns=BASE + 301 * NS)
        assert e.ms["m"]["tick"] is None and e.ms["m"]["tick_conflict"]
        assert e.ms["m"]["skips"][CELL] == "unknown_conflicting_ticks"


def test_gap_discards_prior_ws_ticks_and_old_catalog_then_reseeds(tmp_path):
    with Engine(tmp_path / "x") as e:
        rows = seeds(tick=".01")
        rows[1]["tick_size"] = rows[2]["tick_size"] = ".001"
        e.process_segment("a", rows + [row("gap", 32, since_ns=BASE + 31 * NS)])
        assert not e.ms["m"]["ws_tick"] and e.ms["m"]["tick"] is None
        stale = {
            **market(tick=".001"),
            "recv_ns": BASE + 33 * NS,
            "source_received_ms": BASE // 1_000_000,
        }
        e.process_segment(
            "b",
            [
                stale,
                {**book(34), "tick_size": ".01"},
                {
                    **book(34, "mB", [[".001", "100"]], [[".005", "10"]]),
                    "tick_size": ".01",
                },
                delta(310, ".98", "40"),
            ],
            end_ns=BASE + 336 * NS,
        )
        assert e.ms["m"]["skips"][CELL] == "tick" and e.ms["m"]["tick"] == 100


def test_post_payout_conflict_reverses_once_keeps_evidence_and_health(tmp_path):
    with Engine(tmp_path / "x") as e:
        enter(e)
        win = row(
            "settlement",
            314,
            winner_token="mA",
            closed_ms=(BASE + 314 * NS) // 1_000_000,
        )
        e.process_segment("paid", [trade(305, ".995", "20"), win])
        assert D(e.summary()["cells"][CELL]["settled_net_usd"]) == D(".050")
        others = [{**r, "recv_ns": BASE + 320 * NS} for r in seeds("z")]
        e.process_segment(
            "next", others + [delta(550, ".98", "40", "zA")], end_ns=BASE + 622 * NS
        )
        e.process_segment(
            "dispute", [row("market_resolved", 625, winning_asset_id="mB")]
        )
        for k in range(2):
            e.process_segment(str(k), [{**win, "recv_ns": BASE + (626 + k) * NS}])
        s = e.summary()["cells"][CELL]
        assert (
            not s["settled_amounts_exact"]
            and s["settled_filled"] == 0
            and D(s["settled_net_usd"]) == 0
        )
        assert (
            s["capital_sequence_uncertain"]
            and s["possibly_capital_dependent_orders"] == 1
        )
        assert D(s["free_cash_floor_usd"]) == D("940.05") and D(
            s["committed_usd"]
        ) == D("59.95")
        assert (
            next(x for x in e.loss_exhibits() if x["cell"] == CELL)["classification"]
            == "outcome_conflict_pending"
        )
        assert "m" in e.watched()


@pytest.mark.parametrize(
    "seconds,signals,orders", [(300, 0, 0), (301, 1, 0), (302, 1, 1)]
)
def test_strict_admission_deadline_including_pending_and_late_markets(
    tmp_path, seconds, signals, orders
):
    path = tmp_path / "x"
    with Engine(path) as e:

        def initial():
            yield seeds()[0]
            e.set_admission_deadline(BASE + seconds * NS)
            yield from seeds()[1:]
            yield delta(250, ".98", "40")

        e.process_segment("a", initial(), end_ns=BASE + 303 * NS)
    with Engine(path) as e:
        assert (
            e.summary()["signals"] == signals
            and e.summary()["cells"][CELL]["orders"] == orders
        )
        later = [{**r, "recv_ns": BASE + 304 * NS} for r in seeds("z")]
        e.process_segment(
            "b",
            later
            + [
                trade(305, ".995", "20"),
                row(
                    "settlement",
                    311,
                    winner_token="mA",
                    closed_ms=(BASE + 311 * NS) // 1_000_000,
                ),
                delta(550, ".98", "40", "zA"),
            ],
            end_ns=BASE + 690 * NS,
        )
        x = e.summary()
        assert x["signals"] == signals and x["cells"][CELL]["settled_filled"] == orders
