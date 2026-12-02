"""The public SQLite tape, including carry-in, missing marks and UTC boundaries."""

import json

import pytest

from .quoter_engine import MINUTE, initial_state, step, summary
from .quoter_account import report
from .quoter_report import build_report, render_markdown
from .quoter_store import database, pack, put

T = 20000 * 1440
BOOK = {"bids": [[0.05, 100]], "asks": [[0.95, 100]]}


def row(cid="a", rate=720):
    return dict(
        cid=cid,
        size=20,
        rate=rate,
        yes_bid=0.45,
        no_bid=0.45,
        band_cents=20,
        eligible=True,
        yes_only_inside=True,
        no_only_inside=True,
    )


def ev(kind, tick, offset=0, **kwargs):
    return dict(kind=kind, ts_ms=tick * MINUTE + offset, **kwargs)


def priced(tick, cid="a", delay=17):
    return ev(
        "sample",
        tick,
        30000,
        cid=cid,
        yes_book=BOOK,
        book_ms=tick * MINUTE + 30000 - delay,
    )


def minute(db, state, tick, events, *, public=True):
    rec = [r for e in events for r in step(state, e)]
    audit = dict(
        inputs=events,
        summary=summary(state, (tick + 1) * MINUTE - 1),
        unmatched_markets=[] if public else ["a"],
        public_prints_available=public,
        boundary_prints_ignored=0,
    )
    db.execute("INSERT INTO accounted VALUES (?,?,?)", (tick, pack(rec), pack(audit)))
    db.execute(
        "INSERT INTO decisions VALUES (?,?,?,?)",
        (tick, tick * MINUTE - 1, "sealed", pack({})),
    )
    db.execute(
        "INSERT INTO breadth VALUES (?,?,?)",
        (
            tick,
            1,
            pack({"listed": 21, "scored": 18, "zero": 4, "zero_pool_usd_day": 55}),
        ),
    )
    put(db, "account", state)


def test_empty_decisions_and_missing_accounting_are_independent(tmp_path):
    db = database(tmp_path / "paper.db")
    state = initial_state()
    offers = [row()]
    for i, (reason, roster, rows) in enumerate(
        [
            ("sealed", ["a"], offers),
            ("sealed", ["a"], []),
            ("sealed", [], []),
            ("missed_live_deadline", [], []),
            ("sealed", ["a"], [dict(row(), eligible=False)]),
            ("unconfirmed_before_boundary", ["a"], []),
            ("missing_recent_book", ["a"], []),
            ("sealed", ["a"], offers),
        ]
    ):
        tick = T + i
        if i < 7:
            minute(db, state, tick, [ev("refresh", tick, markets=rows)])
        payload = dict(
            source_minute=tick - 2 if i != 6 else None, roster=roster, rows=rows
        )
        db.execute(
            "INSERT OR REPLACE INTO decisions VALUES (?,?,?,?)",
            (tick, tick * MINUTE - 50, reason, pack(payload)),
        )
    base = dict(campaign_start=T, variant="B")
    raw = report(db, T, T + 9, **base)["period_detail"]
    updated = report(db, T, T + 9, **base, rewards_root=tmp_path)["period_detail"]
    assert "decision_diagnostics" not in raw
    diagnostics = updated["decision_diagnostics"]
    assert sum(diagnostics["input_minutes"].values()) == 9
    assert diagnostics["confirmed_zero_placement_minutes"] == 6
    assert diagnostics["missing_accounting_minutes"] == 2
    by_time = {r["minute"]: r for r in diagnostics["exceptions"]}
    assert T not in by_time  # both models placed, despite zero fills
    assert [by_time[T + i]["state"] for i in range(1, 9)] == [
        "no_rows",
        "empty_roster",
        "missed_cutoff",
        "no_eligible_rows",
        "unconfirmed_before_boundary",
        "missing_recent_book",
        "eligible_rows",
        "missing_decision",
    ]
    assert by_time[T + 1]["placements"] == {"P": 0, "O": 0}
    assert by_time[T + 1]["source_minute"] == T - 1
    assert by_time[T + 4]["row_count"] == 1 and by_time[T + 4]["eligible_count"] == 0
    assert by_time[T + 7]["placements"] is None and by_time[T + 8]["placements"] is None
    assert "нет квитанции" in render_markdown(updated)
    assert "Решения и пропуски минутного учёта" not in render_markdown(raw)


def test_threshold_carries_across_period_not_utc_midnight_or_markets(tmp_path):
    db = database(tmp_path / "paper.db")
    s = initial_state()
    for t in (T - 2, T - 1, T):
        minute(
            db,
            s,
            t,
            [
                ev("refresh", t, markets=[row(), row("b", 360)]),
                priced(t),
                priced(t, "b", 0),
            ],
        )
    data = build_report(db, T - 1, T + 1, campaign_start=T - 2)
    for m in data["models"].values():
        assert m["gross_known_usd"] == pytest.approx(1.5)
        assert m["threshold_delta_usd"] == 1.0
        assert m["net_model_usd"] == 1.0
        first, last = m["utc_days"].values()
        assert first["gross_known_usd"] == 0.75 and first["threshold_delta_usd"] == 1.0
        assert (
            first["utc_day_closed"]
            and not first["full_day_in_report"]
            and not first["full_day_since_launch"]
        )
        assert last["threshold_delta_usd"] == 0 and not last["utc_day_closed"]
        assert (
            m["exact_books"] == m["previous_books"] == 2 and m["book_age_max_ms"] == 17
        )
    assert data["observed_payout_usd"] is None and not data["payout_observed"]
    assert data["universe"]["observations"]["zero_pool_usd_day"]["mean"] == 55
    assert "неполный день" in render_markdown(data)
    assert data == json.loads(json.dumps(data, allow_nan=False))


@pytest.mark.parametrize(
    "initial,prior_known,prior_missing,current_cid,current_rate,credit,uncertain",
    [
        (T, 0, 720, "a", 720, 0, True),  # $0.50 + up to $0.50
        (T, 1152, 432, "a", 576, 1.2, True),  # $0.80 + gap before, $0.40 in period
        (T, 1440, 720, "a", 720, 0.5, False),  # threshold already reached
        (T, 0, 720, "a", 0, 0, False),  # no period accrual
        (T, 0, 144, "a", 144, 0, False),  # maximum possible total is $0.20
        (T, 0, 0, "a", 1440, 1, False),  # zero-rate missing probe
        (T, 0, 720, "b", 720, 0, False),  # another market
        (T - 2, 0, 720, "a", 720, 0, False),  # another UTC day
    ],
)
def test_prior_missing_reward_can_change_period_threshold(
    tmp_path,
    initial,
    prior_known,
    prior_missing,
    current_cid,
    current_rate,
    credit,
    uncertain,
):
    db = database(tmp_path / "paper.db")
    state = initial_state()
    t = initial + 1
    minute(
        db,
        state,
        initial,
        [ev("refresh", initial, markets=[row("a", prior_known)]), priced(initial)],
    )
    minute(
        db,
        state,
        t,
        [
            ev("refresh", t, markets=[row("a", prior_missing)]),
            ev("sample", t, 30000, cid="a", valid=False, book_ms=None, yes_book=None),
        ],
    )
    minute(
        db,
        state,
        t + 1,
        [
            ev("refresh", t + 1, markets=[row(current_cid, current_rate)]),
            priced(t + 1, current_cid),
        ],
    )
    report = build_report(db, t + 1, t + 2, campaign_start=initial)
    for model in report["models"].values():
        (day_row,) = model["utc_days"].values()
        assert model["threshold_delta_usd"] == pytest.approx(credit)
        assert model["missing_samples"] == 0
        if uncertain:
            assert model["net_model_usd"] is None
            assert day_row["prior_missing_reward_samples"] == {"a": 1}
        else:
            assert model["net_model_usd"] == pytest.approx(credit)
            assert "prior_missing_reward_samples" not in day_row
    assert (
        "Итог с наградой за период неизвестен." in render_markdown(report)
    ) == uncertain


def test_boundary_inventory_pnl_and_fill_cohort_ignore_later_checkpoint(tmp_path):
    db = database(tmp_path / "paper.db")
    s = initial_state()

    def trade(t, cid, tid, price, side):
        return ev(
            "trade",
            t,
            1000,
            cid=cid,
            trade_id=tid,
            outcome=side,
            side="SELL",
            price=price,
            size=3,
        )

    def mark(t, price, age=0):
        return ev("mark", t, cid="a", mid=price, book_ms=t * MINUTE - age)

    minute(
        db,
        s,
        T,
        [
            mark(T, 0.50),
            ev("refresh", T, markets=[row()]),
            trade(T, "a", "one", 0.44, 0),
            priced(T),
        ],
    )
    for t in range(T + 1, T + 8):
        events = [mark(t, 0.55, 2500), ev("refresh", t, markets=[row()])]
        if t == T + 1:
            events.append(
                trade(t, "a", "two", 0.45, 1)
            )  # O agent completes a pair at the level.
        events.append(priced(t))
        minute(db, s, t, events)
    data = build_report(db, T + 1, T + 8, campaign_start=T)
    p, o = (data["models"][k] for k in ("P", "O"))
    assert p["fills"] == 0 and o["fills"] == 1
    assert o["smaller_prints"] == 1 and o["merged_shares"] == 20
    assert o["pair_pnl_usd"] == pytest.approx(2)
    assert o["opening_mark_pnl_usd"] == pytest.approx(1)
    assert o["closing_mark_pnl_usd"] == 0 and o["trading_pnl_usd"] == pytest.approx(1)
    assert p["trading_pnl_usd"] == pytest.approx(1)
    assert o["markouts"]["5"]["known"] == 1 and p["markouts"]["5"]["known"] == 0
    assert o["markouts"]["5"]["mean_per_share"] == pytest.approx(0)
    assert o["markouts"]["5"]["previous_10_minutes"] == 1
    assert o["markouts"]["5"]["max_age_ms"] == 2500
    assert o["markouts"]["30"]["pending"] == o["markouts"]["120"]["pending"] == 1
    assert o["markouts"]["30"]["pnl_usd"] is None
    minute(db, s, T + 8, [mark(T + 8, 0.02), ev("refresh", T + 8, markets=[])])
    assert data == build_report(db, T + 1, T + 8, campaign_start=T)


def test_missing_book_pending_and_empty_period_are_distinct(tmp_path):
    db = database(tmp_path / "paper.db")
    s = initial_state()
    minute(
        db,
        s,
        T,
        [
            ev("refresh", T, markets=[row()]),
            ev(
                "trade",
                T,
                1000,
                cid="a",
                trade_id="x",
                outcome=0,
                side="SELL",
                price=0.44,
                size=1,
            ),
            ev("sample", T, 30000, cid="a", valid=False),
        ],
    )
    for t in range(T + 1, T + 7):
        minute(
            db, s, t, [ev("mark", t, cid="a", mid=None), ev("refresh", t, markets=[])]
        )
    data = build_report(db, T, T + 7, campaign_start=T)
    for m in data["models"].values():
        assert m["missing_samples"] == 1 and m["gross_known_usd"] is None
        assert m["end_inventory_cost_usd"] == 9 and m["closing_mark_pnl_usd"] is None
        assert (
            m["markouts"]["5"]["missing"] == 1 and m["markouts"]["30"]["pending"] == 1
        )
        assert m["trading_pnl_usd"] is None and m["net_model_usd"] is None
    empty = build_report(db, T + 7, T + 367, campaign_start=T)
    assert empty["accounted_minutes"] == 0 and empty["minutes_expected"] == 360
    for m in empty["models"].values():
        assert m["end_inventory_cost_usd"] is None and m["gross_known_usd"] is None
    assert "н/д" in render_markdown(empty)
    with pytest.raises(ValueError):
        build_report(db, T, T, campaign_start=T)


def test_daily_report_readonly_and_old_snapshot_without_position_details(tmp_path):
    db = database(tmp_path / "paper.db")
    state = initial_state()
    minute(db, state, T, [ev("refresh", T, markets=[])])
    audit = summary(state, (T + 1) * MINUTE - 1)
    for m in audit.values():
        m.pop("open_inventory", None)
    packed = pack(
        dict(
            summary=audit,
            public_prints_available=True,
            boundary_prints_ignored=0,
            unmatched_markets=[],
            inputs=[],
        )
    )
    db.executemany(
        "INSERT INTO accounted VALUES (?,?,?)",
        ((t, pack([]), packed) for t in range(T + 1, T + 1440)),
    )
    db.commit()
    db.execute("PRAGMA query_only=1")
    d = build_report(db, T, T + 1440, campaign_start=T)
    assert d["minutes_expected"] == d["accounted_minutes"] == 1440
    for m in d["models"].values():
        row = next(iter(m["utc_days"].values()))
        assert row["full_day_in_report"] and row["utc_day_closed"]
        assert (
            m["gross_known_usd"]
            == m["threshold_delta_usd"]
            == m["trading_pnl_usd"]
            == 0
        )
        assert m["open_inventory"] is None
    assert "нет открытых позиций" in render_markdown(d)


def test_band_half_minute_counts_each_placement_once_and_unknowns(tmp_path):
    db = database(tmp_path / "paper.db")
    s = initial_state()
    cids = (
        "both",
        "just_yes",
        "absent",
        "partial",
        "no_observation",
        "legacy",
        "legacy_paid",
    )
    quotes = [dict(kind="quote", model="O", cid=c, ts_ms=T * MINUTE) for c in cids]
    probe = ev("sample", T, 30000, model="O", reward_usd=None, status="unknown")
    samples = [
        dict(probe, cid="both", yes_in_band=True, no_in_band=True),
        dict(
            probe,
            cid="just_yes",
            yes_in_band=True,
            no_in_band=False,
            reward_usd=0,
            own=0,
        ),
        dict(probe, cid="absent", status="no_live_order", reward_usd=0),
        dict(probe, cid="partial", yes_in_band=True, no_in_band=None),
        dict(probe, cid="legacy", own=0, reward_usd=0),
        dict(probe, cid="legacy_paid", own=3, reward_usd=1),
    ]
    minute(db, s, T, [])
    db.execute("UPDATE accounted SET records=?", (pack(quotes + samples),))
    for variant, title in (("B", "без рынков температуры"), ("V", "на часовом отборе")):
        data = build_report(db, T, T + 2, campaign_start=T, variant=variant)
        assert title in render_markdown(data) and data["variant"] == variant
        assert data["accounted_minutes"] == 1 and data["minutes_expected"] == 2
        b = data["models"]["O"]["band_at_sample"]
        assert (b["both_in"], b["one_in"], b["neither_in"], b["unknown_pair"]) == (
            1,
            1,
            1,
            4,
        )
        assert (b["any_in"], b["unknown_any"], b["classified_any_market_minutes"]) == (
            4,
            2,
            5,
        )
        assert (
            b["quoted_market_minutes"] == 7
            and b["fraction_any_among_classified"] == 0.8
        )
        assert (
            data["models"]["P"]["band_at_sample"]["fraction_any_among_classified"]
            is None
        )
    with pytest.raises(ValueError, match="variant"):
        build_report(db, T, T + 1, campaign_start=T, variant="unknown")


def test_individual_resolution_after_merge_and_late_marks_keep_original_date(tmp_path):
    db = database(tmp_path / "paper.db")
    s = initial_state()

    def trade(cid, side, t, px):
        return ev(
            "trade",
            t,
            1000,
            cid=cid,
            trade_id=f"t-{side}",
            outcome=side,
            side="SELL",
            price=px,
            size=20,
        )

    minute(
        db, s, T, [ev("refresh", T, markets=[row()]), trade("a", 0, T, 0.44), priced(T)]
    )
    minute(
        db,
        s,
        T + 1,
        [
            ev("refresh", T + 1, markets=[row()]),
            trade("a", 1, T + 1, 0.45),
            priced(T + 1),
        ],
    )
    before = build_report(db, T, T + 2, campaign_start=T, variant="B")
    current = before["models"]["O"]["fill_valuations"]["current"]
    assert [
        (f["at_120m"]["status"], f["at_resolution"]["status"]) for f in current
    ] == [("pending", "unobserved"), ("pending", "unobserved")]
    assert before["models"]["O"]["merged_shares"] == 20
    assert before["resolution_tracking"] == "all_filled_markets"
    resolution_counts = before["models"]["O"]["fill_valuation_totals"]["current"][
        "at_resolution"
    ]
    assert resolution_counts["unobserved"] == 2 and resolution_counts["pending"] == 0
    default = build_report(db, T, T + 2, campaign_start=T)
    assert "исход может остаться неизвестным" in render_markdown(default)
    # First fill matures at +121 on the minute grid; the second fill matures a minute later.
    for t in (T + 121, T + 122):
        minute(db, s, t, [ev("mark", t, cid="a", mid=0.4, book_ms=t * MINUTE)])
    marks = build_report(db, T + 121, T + 123, campaign_start=T, variant="B")
    early = marks["models"]["O"]["fill_valuations"]["matured_prior_fills"]
    assert [f["at_120m"]["pnl_usd"] for f in early] == pytest.approx([-1, 3])
    assert all("at_resolution" not in f for f in early)
    assert [
        f["at_120m"]["observed_price_for_bought_side"] for f in early
    ] == pytest.approx([0.4, 0.6])
    assert all(
        f["at_120m"]["elapsed_fill_to_mark_ms"] == 121 * MINUTE - 1000 for f in early
    )
    assert (
        marks["models"]["P"]["fill_valuation_totals"]["matured_prior_fills"]["at_120m"][
            "known"
        ]
        == 1
    )
    t = T + 150
    received = t * MINUTE + 1000
    minute(
        db, s, t, [ev("settle", t, 3000, cid="a", yes_payout=0, observed_ms=received)]
    )
    assert before == build_report(db, T, T + 2, campaign_start=T, variant="B")
    assert marks == build_report(db, T + 121, T + 123, campaign_start=T, variant="B")
    resolution = build_report(db, t, t + 1, campaign_start=T, variant="B")
    o = resolution["models"]["O"]
    finals = o["fill_valuations"]["matured_prior_fills"]
    assert [f["at_resolution"]["pnl_usd"] for f in finals] == pytest.approx([-9, 11])
    assert all(f["at_resolution"]["observed_ms"] == received for f in finals)
    assert all(f["at_resolution"]["applied_ms"] == received + 2000 for f in finals)
    assert all("at_120m" not in f for f in finals)
    assert o["fills"] == 0 and o["settlement_pnl_known_usd"] == 0
    total = o["fill_valuation_totals"]["matured_prior_fills"]["at_resolution"]
    assert total["known"] == 2 and total["known_pnl_usd"] == pytest.approx(2)
    assert total["known_losses_usd"] == pytest.approx(-9)
    whole = build_report(db, T, t + 1, campaign_start=T, variant="B")["models"]["O"]
    assert whole["fill_valuation_totals"]["current"]["at_resolution"] == total
    assert not whole["fill_valuations"]["matured_prior_fills"]
