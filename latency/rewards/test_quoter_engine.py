import json

import pytest

from latency.rewards.quoter_engine import (
    HORIZONS,
    MINUTE,
    initial_state,
    step,
    summary,
    watched,
)

T = 1796083200000  # UTC midnight
assert T % (1440 * MINUTE) == 0
BOOK = {"bids": [[0.05, 100]], "asks": [[0.95, 100]]}


def row(cid="a", size=20, rate=1440.0, yes=0.45, no=0.45, **extra):
    return dict(
        cid=cid,
        size=size,
        rate=rate,
        band_cents=20.0,
        yes_bid=yes,
        no_bid=no,
        eligible=True,
        yes_only_inside=True,
        no_only_inside=True,
        **extra,
    )


def emit(s, kind, at, **fields):
    return step(s, dict(kind=kind, ts_ms=at, **fields))


def refresh(s, t, *markets):
    return emit(s, "refresh", t, markets=list(markets))


def trade(s, ts, tid, outcome, side, price, size=1, **fields):
    return emit(
        s,
        "trade",
        ts,
        cid="a",
        trade_id=tid,
        outcome=outcome,
        side=side,
        price=price,
        size=size,
        **fields,
    )


def test_models_diverge_and_deduplicate_complement_prints():
    s = initial_state()
    refresh(s, T, row())
    assert not trade(s, T, "boundary", 0, "SELL", 0.44)
    got = trade(s, T + 1000, "samelevel", 1, "BUY", 0.55)
    assert [(r["model"], r["outcome"], r["price"], r["print_size"]) for r in got] == [
        ("O", 0, 0.45, 1)
    ]
    assert got[0]["size"] == 20 and got[0]["print_smaller_than_quote"]
    assert not trade(s, T + 1000, "samelevel", 1, "BUY", 0.55)
    got = trade(s, T + 2000, "through", 0, "SELL", 0.44)
    assert [r["model"] for r in got] == ["P"]
    assert not trade(s, T + 3000, "new", 0, "SELL", 0.43)
    got = trade(s, T + 4000, "other", 0, "BUY", 0.56)
    assert [r["merged_shares"] for r in got] == [20, 20]
    assert all(
        v["free_usd"] == 200
        and v["pair_pnl_usd"] == pytest.approx(2)
        and v["inventory_cost_usd"] == 0
        for v in summary(s).values()
    )
    # No same-minute refilling, even after merging. A replayed print cannot fill a new quote.
    assert not trade(s, T + 5000, "again", 1, "BUY", 0.6)
    refresh(s, T + MINUTE, row())
    assert not trade(s, T + MINUTE + 1000, "other", 0, "BUY", 0.56)
    assert not trade(
        s, T + MINUTE + 2000, "late", 0, "SELL", 0.44, venue_ms=T + MINUTE - 10
    )
    assert trade(s, T + MINUTE + 3000, "fresh", 0, "SELL", 0.44)


def test_inventory_stays_locked_when_unselected_priority_and_models_have_separate_budgets():
    s = initial_state(20)
    refresh(s, T, row(), row("b"))
    assert "a" in watched(s) and "b" not in watched(s)
    trade(s, T + 1000, "hit", 0, "SELL", 0.45)
    refresh(s, T + MINUTE, row("b"), row(selected=False))
    p, o = summary(s).values()
    assert p["locked_usd"] == 20 and o["locked_usd"] == 9
    assert o["free_usd"] == 11
    got = refresh(s, T + 2 * MINUTE, row("b"), row())
    assert [(r["model"], r["cid"], r["live"]) for r in got if r["kind"] == "quote"] == [
        ("P", "b", [True, True]),
        ("O", "a", [False, True]),
    ]
    assert json.loads(json.dumps(s)) == s


def test_one_dollar_floor_per_market_and_day_unfinished_day_and_missing_sample():
    start = T - MINUTE
    s = initial_state()
    refresh(s, start, row(rate=1440), row("b", rate=720))
    for cid in ("a", "b"):
        got = emit(s, "sample", start + 30_000, cid=cid, yes_book=BOOK, valid=True)
        assert all(x["share"] == 1 and x["competitor"] == 0 for x in got)
        assert not emit(s, "sample", start + 30_000, cid=cid, yes_book=BOOK, valid=True)
    assert summary(s)["P"]["reward_raw_usd"] == 1.5
    assert summary(s)["P"]["reward_final_usd"] is None
    assert summary(s, T)["P"]["reward_final_usd"] == 1
    refresh(s, T, row(rate=720))
    refresh(s, T + MINUTE, row(rate=720))  # no sample at the half minute
    assert summary(s)["P"]["missing_samples"] == 1
    assert summary(s, T + 1440 * MINUTE)["P"]["reward_final_usd"] is None


def test_realized_losses_and_unknown_gap_consume_capital():
    s = initial_state(21)
    refresh(s, T, row(yes=0.8, no=0.1))
    trade(s, T + 1000, "yes", 0, "SELL", 0.7)
    refresh(s, T + MINUTE, row(yes=0.1, no=0.8))
    for model in ("P", "O"):
        # 16 dollars of occupied inventory and a 16-dollar bid cannot fit.
        assert s["accounts"][model]["markets"]["a"]["order"] is None
    refresh(s, T + 2 * MINUTE, row(yes=0.75, no=0.24))
    trade(s, T + 2 * MINUTE + 2000, "no", 1, "SELL", 0.23)
    assert summary(s)["P"]["paper_capital_limit_usd"] == pytest.approx(20.2)
    refresh(s, T + 3 * MINUTE, row())
    emit(s, "gap", T + 3 * MINUTE + 2000, cid="a", start_ms=T + 3 * MINUTE + 1000)
    assert not trade(s, T + 3 * MINUTE + 3000, "unknown", 0, "SELL", 0.01)
    refresh(s, T + 4 * MINUTE, row("b"), row())
    p = summary(s)["P"]
    assert (
        p["uncertain_markets"] == ["a"]
        and p["locked_usd"] == 20
        and p["missing_samples"] >= 1
    )
    assert (
        emit(s, "settle", T + 4 * MINUTE + 1, cid="a", yes_payout=1)[0]["pnl_usd"]
        is None
    )


def test_markouts_use_real_future_boundaries_fallback_and_never_newer_book():
    s = initial_state()
    refresh(s, T, row())
    trade(s, T + 1000, "yes", 0, "SELL", 0.4)
    emit(s, "mark", T + 5 * MINUTE, cid="a", mid=0.6)
    r = emit(s, "mark", T + 6 * MINUTE, cid="a", mid=None)
    assert all(
        e["horizon_min"] == 5
        and e["per_share"] == pytest.approx(0.15)
        and e["source"] == "previous_10_minutes"
        for e in r
    )
    # No mark at the 30-minute deadline. A later callback with an older-stamped book must not backfill the missed mark.
    r = emit(s, "mark", T + 32 * MINUTE, cid="a", mid=0.7, book_ms=T + 31 * MINUTE)
    assert all(e["horizon_min"] == 30 and e["source"] == "missing" for e in r)
    emit(s, "settle", T + 100 * MINUTE, cid="a", yes_payout=1)
    assert "a" in watched(s)
    r = emit(s, "mark", T + 121 * MINUTE, cid="a", mid=None)
    assert all(e["horizon_min"] == 120 and e["source"] == "settlement" for e in r)
    assert not watched(s)
    assert summary(s)["P"]["settlement_pnl_usd"] == pytest.approx(11)
    assert all(
        summary(s)["P"]["markouts"][str(h)]["known"]
        + summary(s)["P"]["markouts"][str(h)]["missing"]
        == 1
        for h in HORIZONS
    )


def test_state_checkpoint_and_tape_replay_match_each_other():
    s = initial_state()
    refresh(s, T, row())
    trade(s, T + 2000, "t", 1, "BUY", 0.6)
    copy = json.loads(json.dumps(s))
    for a in (s, copy):
        emit(a, "sample", T + 30_000, cid="a", yes_book=BOOK)
        refresh(a, T + MINUTE, row())
        trade(a, T + MINUTE + 1000, "u", 1, "SELL", 0.3)
        with pytest.raises(ValueError, match="chronological"):
            emit(a, "mark", T, cid="a", mid=0.3)
    assert summary(copy) == summary(s) and copy == s


def test_causal_book_age_and_new_minimum_do_not_overpay_old_quotes():
    s = initial_state()
    refresh(s, T, row(), row("b"))
    stale = emit(s, "sample", T + 30_000, cid="a", yes_book=BOOK, book_ms=T - 1)
    assert all(r["reward_usd"] is None and r["book_age_ms"] == 30_001 for r in stale)
    changed = emit(
        s, "sample", T + 30_000, cid="b", yes_book=BOOK, book_ms=T + 27_000, minimum=25
    )
    assert all(
        r["share"] == 0 and r["own"] == 0 and r["book_age_ms"] == 3_000 for r in changed
    )
    # Querying a far-future calendar date cannot finalize an unfinished morning of evidence.
    assert summary(s, T + 1440 * MINUTE)["O"]["reward_final_usd"] is None


def test_boundary_inventory_lists_actual_quantity_and_valuation_timestamp():
    s = initial_state()
    refresh(s, T, row())
    trade(s, T + 1000, "one", 0, "SELL", 0.4)
    emit(s, "mark", T + MINUTE, cid="a", mid=0.5, book_ms=T + MINUTE - 100)
    (position,) = summary(s)["P"]["open_inventory"]
    assert position == dict(
        cid="a",
        yes_shares=20,
        no_shares=0,
        cost_usd=9,
        uncertain=False,
        mark_yes=0.5,
        mark_ms=T + MINUTE - 100,
        open_pnl_usd=1,
    )
