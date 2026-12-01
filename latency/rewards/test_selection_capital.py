from .quoter_account import report as period_report
from .quoter_engine import MINUTE, initial_state
from .quoter_report import render_markdown
from .quoter_store import database, pack
from .selection_capital import CASH, report
from .test_quoter_report import T, ev, minute, row


def ranked(db, state, tick, rows, *, roster=None, complete=True, before=(), after=()):
    minute(db, state, tick, [*before, ev("refresh", tick, markets=rows), *after])
    d = dict(
        ranked_minute=tick,
        evaluated_ms=tick * MINUTE - 25,
        source_minute=tick - 1,
        roster=[r["cid"] for r in rows] if roster is None else roster,
        rows=rows,
        list_complete=complete,
    )
    db.execute("UPDATE decisions SET payload=? WHERE minute=?", (pack(d), tick))


def test_real_first_refresh_partial_prices_inventory_and_repeated_cids(tmp_path):
    db = database(tmp_path / "paper.db")
    s = initial_state()
    trade = ev(
        "trade",
        T - 1,
        1000,
        cid="held",
        trade_id="one",
        outcome=0,
        side="SELL",
        price=0.45,
        size=20,
    )
    ranked(db, s, T - 1, [row("held"), dict(row("expires"), size=180)], after=[trade])
    rows = [
        dict(row("large"), size=200),
        dict(row("held"), no_only_inside=False),
        row("repeat"),
        dict(row("ineligible"), eligible=False),
    ]
    roster = [r["cid"] for r in rows] + ["no_recent_book"]
    ranked(db, s, T, rows, roster=roster)
    for t in range(T + 1, T + 60):
        minute(db, s, t, [ev("refresh", t, markets=[])])
    ranked(
        db,
        s,
        T + 60,
        rows,
        roster=roster,
        before=[ev("settle", T + 60, cid="held", yes_payout=1)],
    )
    d = report(db, T - 1, T + 61, campaign_start=T - 1, variant="A")
    assert d["off_hour_launch"]["minute"] == T - 1
    assert all(
        set(m.values()) == {"quoted"} for m in d["off_hour_launch"]["outcomes"].values()
    )
    first, second = [r["outcomes"] for r in d["calendar_selections"]]
    assert first["P"] == dict(
        large="quoted",
        held=CASH,
        repeat=CASH,
        ineligible="ineligible",
        no_recent_book="missing_priced_row",
    )
    assert first["O"] == dict(
        large=CASH,
        held="remaining_side_outside_band",
        repeat="quoted",
        ineligible="ineligible",
        no_recent_book="missing_priced_row",
    )
    for model in ("P", "O"):
        assert second[model] == dict(
            large="quoted",
            held="already_settled",
            repeat=CASH,
            ineligible="ineligible",
            no_recent_book="missing_priced_row",
        )
        m = d["models"][model]
        assert (
            m["partly_measured_hours"]
            == m["hours_with_cash_skips"]
            == m["scheduled_hours"]
            == 2
        )
        assert m["unmeasurable_hours"] == 0
    assert d["models"]["P"]["market_selections_skipped_for_cash"] == 3
    assert d["models"]["O"]["market_selections_skipped_for_cash"] == 2
    # A later report still needs the earlier campaign events and excludes its off-hour start.
    later = report(db, T, T + 1, campaign_start=T - 1, variant="A")
    assert (
        later["off_hour_launch"] is None
        and later["calendar_selections"][0]["outcomes"] == first
    )


def test_empty_unavailable_or_gap_in_replay(tmp_path):
    db = database(tmp_path / "paper.db")
    s = initial_state()
    ranked(db, s, T, [], complete=False)
    ranked(db, s, T + 60, [], complete=True)
    ranked(db, s, T + 120, [row()])
    ranked(db, s, T + 180, [row()])
    db.execute("DELETE FROM accounted WHERE minute=?", (T + 180,))
    d = report(db, T, T + 241, campaign_start=T, variant="A")
    assert d["off_hour_launch"] is None
    assert [r["status"] for r in d["calendar_selections"]] == [
        "incomplete_reward_lists",
        "empty_after_filters",
        "missing_prior_accounting",
        "missing_accounting",
        "missing_decision",
    ]
    for m in d["models"].values():
        assert m["unmeasurable_hours"] == 4 and m["empty_after_filters_hours"] == 1
        assert (
            m["hours_with_cash_skips"] == m["market_selections_skipped_for_cash"] == 0
        )


def test_normal_day_report_includes_24_calendar_hours_plus_off_hour_launch(tmp_path):
    db = database(tmp_path / "paper.db")
    start = T + 11
    ranked(db, initial_state(), start, [])
    d = period_report(
        db, start, start + 1440, campaign_start=start, rewards_root=tmp_path
    )["period_detail"]
    block = d["selection_capital"]
    assert block["off_hour_launch"]["minute"] == start
    assert [r["minute"] for r in block["calendar_selections"]] == list(
        range(T + 60, T + 1441, 60)
    )
    assert (
        block["models"]["P"]["unmeasurable_hours"]
        == block["models"]["O"]["scheduled_hours"]
        == 24
    )
    assert "0/24" in render_markdown(d)


def test_uncertain_reserve_and_realized_loss_reduce_available_cash(tmp_path):
    db = database(tmp_path / "paper.db")
    state = initial_state()
    ranked(
        db,
        state,
        T - 1,
        [dict(row("lost"), size=50), dict(row("uncertain"), size=130)],
        after=[
            ev(
                "trade",
                T - 1,
                1000,
                cid="lost",
                trade_id="one",
                outcome=0,
                side="SELL",
                price=0.44,
                size=50,
            ),
            ev("gap", T - 1, 2000, cid="uncertain"),
        ],
    )
    ranked(
        db,
        state,
        T,
        [
            row("uncertain"),
            dict(row("too_large"), size=50),
            dict(row("small"), size=10),
        ],
        before=[ev("settle", T, cid="lost", yes_payout=0)],
    )
    d = report(db, T, T + 1, campaign_start=T - 1, variant="A")
    for model in ("P", "O"):
        # 200 - 22.50 realized paper loss - 130 unknown reserve = 47.50.
        assert d["calendar_selections"][0]["outcomes"][model] == {
            "uncertain": "uncertain_previous_inventory",
            "too_large": CASH,
            "small": "quoted",
        }
