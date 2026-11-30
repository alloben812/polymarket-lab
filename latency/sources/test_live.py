from datetime import datetime
from decimal import Decimal
from latency.sources.analyze import evaluate, paper
from latency.sources.feeds import candle_facts, sports_facts, weather_facts, metar_value


def market(**updates):
    return {
        "condition_id": "cid",
        "event": "match",
        "family": "test",
        "tokens": {"Yes": "y", "No": "n"},
        "source": "verified test",
        "independent": True,
        "delay_s": 0,
        "fee_rate": 0.05,
        **updates,
    }


def test_candle_uses_closed_current_consecutive_bar_and_strict_tie():
    m = market(end_ms=120000, threshold="100")

    def event(end, price, final=True):
        return {"k": {"T": end - 1, "s": "BTCUSDT", "i": "1m", "x": final, "c": price}}

    state = {}
    group = {"BTCUSDT": [m]}
    assert not candle_facts(event(60000, "101"), 60200, group, state)
    assert not candle_facts(event(120000, "99", False), 119901, group, state)
    result = candle_facts(event(120000, "100"), 120110, group, state)
    assert result[0]["token"] == "n" and result[0]["source_value"] == "100"
    assert not candle_facts(event(120000, "100"), 120200, group, state)


def test_sports_delta_observed_without_inventing_event_clock():
    m = market(tokens={"Lakers": "one", "Jazz": "two"})
    source = {
        "gameId": 42,
        "live": True,
        "homeTeam": "Los Angeles Lakers",
        "awayTeam": "Utah Jazz",
        "score": "10-10",
    }
    state = {}
    group = {"42": [m]}
    assert sports_facts(source, 5000, group, state) == []
    hit = sports_facts(dict(source, score="12-10"), 5500, group, state)[0]
    assert hit["token"] == "one" and hit["source_ms"] is None
    assert sports_facts(dict(source, score="12-10"), 6500, group, state) == []


def test_awc_routine_only_rounding_and_irreversible_crossing():
    day = "2026-11-30"
    t = int(datetime.fromisoformat(day + "T12:00:00+00:00").timestamp())
    m = market(
        station="LFPB", zone="Europe/Paris", local_day=day, op="exact", threshold=14
    )
    state = {}
    group = {"LFPB": [m]}

    def row(value, stamp):
        return {
            "icaoId": "LFPB",
            "obsTime": stamp,
            "rawOb": f"LFPB 301200Z 14/09 RMK T{value}0090",
        }

    assert metar_value(row("1015", t)) == -1
    assert not weather_facts(row("0139", t), t * 1000 + 1000, group, state)
    assert not weather_facts(
        dict(row("0150", t + 1), metarType="SPECI"), t * 1000 + 2000, group, state
    )
    fact = weather_facts(row("0145", t + 3600), (t + 3600) * 1000 + 1000, group, state)[
        0
    ]
    assert fact["token"] == "n" and fact["source_value"] == 15


def book(ask="0.4", size="100", bid="0.35"):
    return {
        "event_type": "book",
        "asks": [{"price": ask, "size": size}],
        "bids": [{"price": bid, "size": "50"}],
    }


def test_fill_intersects_depth_through_arrival_and_stays_within_budget():
    f = {"received_ms": 1100, "source_ms": 1000}
    result = evaluate(
        market(),
        f,
        [
            (990, book()),
            (1020, book(bid="0.36")),
            (1150, book(size="15")),
            (1250, book(size="100")),
        ],
        3000,
        3000,
    )
    assert (
        result["lag_ms"] == 80
        and result["old_usd_at_receipt"] == 40
        and result["old_usd_at_arrival"] == 40
    )
    assert result["paper"]["20"] == {"shares": 15, "cost": 6.0, "fee": 0.18}
    for budget in (20, 50):
        row = paper({Decimal(".4"): Decimal("1000")}, budget, 0.05)
        assert row["cost"] + row["fee"] <= budget + 1e-6


def test_gap_and_unverified_delay_cannot_create_fills():
    f = {"received_ms": 1100, "source_ms": 1000}
    assert (
        evaluate(market(), f, [(990, book()), (1050, None)], 3000, 3000)["paper"]
        is None
    )
    assert (
        evaluate(market(delay_s=None), f, [(990, book())], 3000, 3000)["paper"] is None
    )


def test_revision_sensitive_threshold_is_provisional_and_removals_are_excluded():
    from latency.sources.quakes import transition

    m = market(upper=6, lower=0)
    prev = {str(i): (100, 110) for i in range(6)}
    new = {**prev, "x": (140, 180)}
    row = transition([m], prev, new, 150, 210)[0]
    assert (
        row["outcome"] == "No" and row["source_ms"] == 180 and row["origin_ms"] == 140
    )
    assert row["provisional"] and not row["final"]
    assert not transition([m], new, prev, 210, 300)


def test_receipt_only_keeps_separate_depth_without_labeling_an_edge():
    f = {"received_ms": 1100, "source_ms": None, "previous_ms": 1000}
    row = evaluate(market(), f, [(980, book()), (1130, book(size="25"))], 3000, 3000)
    assert row["lag_ms"] is None and row["paper"] is None
    assert row["previous_reading_diagnostic"]["old_usd_at_arrival"] == 10


def test_soccer_team_contract_uses_names_and_excludes_extra_time_final():
    m = market(teams=["A", "B"], target_team="A")
    source = {
        "gameId": 9,
        "live": True,
        "homeTeam": "B",
        "awayTeam": "A",
        "score": "0-0",
    }
    state = {}
    group = {"9": [m]}
    assert sports_facts(source, 1, group, state) == []
    assert sports_facts(dict(source, score="1-0"), 3, group, state)[0]["token"] == "n"
    assert (
        sports_facts(
            dict(source, score="2-0", ended=True, status="Final", period="FT OT"),
            8,
            group,
            state,
        )
        == []
    )


def test_clock_bracket_needs_two_sides_of_source_time_and_stable_local_clock():
    from latency.sources.source_clock import bracket

    a = {"from_ms": 993, "until_ms": 1003, "mono_ns": 1_000_000, "server_ms": 1000}
    b = {"from_ms": 2000, "until_ms": 2010, "mono_ns": 1_008_000_000, "server_ms": 2005}
    result = bracket(1500, a, b)
    assert result[0] < 1500 < result[1]
    assert bracket(2500, a, b) is None and bracket(1500, None, b) is None
    assert bracket(1500, a, {**b, "mono_ns": 1}) is None


def test_candle_anchor_samples_are_shared_and_future_clock_is_never_used_as_baseline():
    from latency.sources.source_clock import CandleClocks

    anchor = 120_000
    before = dict(from_ms=109980, until_ms=110040, mono_ns=1_000_000, server_ms=110000)
    after = dict(from_ms=120200, until_ms=120260, mono_ns=10_221_000_000, server_ms=120221)
    calls = iter([before, after])
    clocks = CandleClocks([anchor], lambda: next(calls))
    partial = {"data": {"k": {"T": anchor - 1, "i": "1m", "x": False}}}
    clocks.prepare(partial, 100_000)
    clocks.prepare({"k": {"T": anchor + 59999, "i": "1m", "x": False}}, 171_000)
    assert clocks.evidence(anchor, 100_001) == {"clock_pair_error": "no_preclose_sample"}
    clocks.prepare(partial, 110_000)
    clocks.prepare(partial, 111_000)
    for _ in range(3):
        observation = clocks.evidence(anchor, 120_200)
        assert observation["clock_samples"] == [before, after]
        lo, hi = observation["source_time_bounds_ms"]
        assert 119_900 <= lo <= anchor <= hi < 120_200
    assert list(calls) == []
    # A second segment without a live pre-close message cannot reconstruct that sample later.
    late = CandleClocks([anchor], lambda: next(calls))
    late.prepare(partial, anchor + 1)
    assert late.evidence(anchor, anchor + 2) == {"clock_pair_error": "no_preclose_sample"}
