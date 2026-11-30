import json

from latency.sources import daily, first_reaction as fr
from latency.sources.test_reduction import candle_case, chunk


def bbo(t, token, bid, ask):
    return dict(
        t="market",
        ms=t,
        e=dict(event_type="best_bid_ask", asset_id=token, best_bid=bid, best_ask=ask),
    )


def print_at(t, token, side):
    return dict(
        t="market",
        ms=t,
        e=dict(event_type="last_trade_price", asset_id=token, price=".60", side=side),
    )


def feed(*events):
    return [
        dict(t="segment", ms=100000),
        bbo(119000, "1", ".40", ".50"),
        bbo(119900, "2", ".50", ".60"),
        *events,
        dict(t="heartbeat", ms=185000),
    ]


def observe(events, f=None, bound=190000):
    m, default = candle_case()
    tape = fr.Tape(["1", "2"])
    for r in events:
        tape.accept(r)
    return fr.observe(m, f or default, tape, bound, 190000)


def test_source_after_mirrored_quote_before_first_print_and_same_ms_ties():
    d = observe(
        feed(
            bbo(120029, "2", ".49", ".59"),
            bbo(120030, "1", ".41", ".51"),
            print_at(124041, "2", "SELL"),
            print_at(124041, "1", "SELL"),
        )
    )
    assert d["anchor_basis"] == "verified_clock" and d["quote"]["lag_ms"] == 11
    assert d["quote"]["leg"] == "mirror" and d["quote"]["previous_bbo"] == [
        "0.40",
        "0.50",
    ]
    assert (
        d["trade"]["lag_ms"] == -4001 and d["trade"]["aggressor"] == "ambiguous_same_ms"
    )
    assert d["trade"]["lag_bounds_ms"] == [-4002, -4000]


def test_rebound_relative_to_previous_price_and_withdrawal_is_not_a_numeric_quote():
    d = observe(feed(bbo(120060, "1", ".40", ".48"), bbo(120070, "1", ".40", ".49")))
    assert (d["quote"]["received_ms"], d["quote"]["new_bbo"]) == (
        120070,
        ["0.40", "0.49"],
    )
    d = observe(
        feed(
            bbo(120055, "1", ".40", "1"),
            print_at(120060, "1", "BUY"),
            bbo(120065, "1", ".40", ".51"),
            bbo(120070, "1", ".41", ".51"),
        )
    )
    assert d["first_ask_withdrawal_before_quote_ms"] == 120055
    assert d["quote"]["received_ms"] == 120070
    assert d["trade"]["aggressor"] == "toward"
    assert (
        observe(feed(bbo(120050, "1", ".40", "1")))["quote"]["quality"]
        == "no_observation_within_60s"
    )


def test_anchor_uncertainty_separate_for_quote_and_print_ambiguous_direction():
    a = observe(feed(print_at(120005, "2", "SELL"), bbo(120060, "1", ".42", ".50")))
    assert (
        a["quote"]["quality"] == "observed"
        and a["trade"]["quality"] == "print_inside_anchor_bounds"
    )
    a = observe(
        feed(
            bbo(120005, "1", ".4", ".48"),
            bbo(120070, "1", ".4", ".49"),
            print_at(120071, "1", "BUY"),
        )
    )
    assert (
        a["quote"]["quality"] == "bbo_changed_inside_anchor_bounds"
        and a["trade"]["quality"] == "observed"
    )
    m, f = candle_case()
    assert (
        observe(feed(), {**f, "outcome": "No"})["trade"]["quality"]
        == "ambiguous_binary_binding"
    )
    assert (
        observe(feed(), {**f, "source_time_bounds_ms": [120000, 120041]})["quote"][
            "quality"
        ]
        == "invalid_clock_bracket"
    )


def test_gap_missing_mirror_no_print_and_source_interval_are_distinct():
    d = observe(
        feed(
            dict(t="gap", ms=125000, uncertain_since=120020),
            print_at(126000, "1", "BUY"),
            bbo(126100, "2", ".49", ".59"),
        )
    )
    assert d["quote"]["quality"] == d["trade"]["quality"] == "market_feed_gap"
    d = observe(feed(print_at(120041, "1", "BUY"))[2:])
    assert d["quote"]["quality"] == "missing_or_inconsistent_pre_event_bbo"
    assert d["trade"]["quality"] == "missing_pre_event_subscription"
    assert (
        observe(feed(), bound=120040)["trade"]["quality"] == "overlapping_source_facts"
    )
    assert observe(feed(), bound=122000)["trade"]["quality"] == "next_fact_cutoff"
    m, f = candle_case()
    f.update(source_timing=None, source_ms=None, previous_ms=119999)
    d = observe(feed(print_at(120010, "2", "SELL")), f)
    assert d["anchor_basis"] == "previous_source_reading" and d["trade"]["lag_ms"] == 30
    assert d["trade"]["aggressor"] == "toward"
    d = observe(feed(print_at(120045, "1", "BUY"), print_at(120042, "2", "SELL")))
    assert d["trade"]["quality"] == "capture_clock_reversal"


def test_all_contract_coverage_and_event_weighted_distribution():
    _, f = candle_case()
    a = observe(feed(print_at(123041, "2", "BUY")))
    base = {**f, "first_reaction": a}
    second = {**base, "condition_id": "other", "first_reaction": observe(feed())}
    rows = fr.event_rows([base, base, second])
    assert (
        len(rows) == 1
        and rows[0]["contracts"] == 2
        and rows[0]["trade"]["lag_ms"] == -3001
    )
    lost = fr.event_rows([base, {**second, "first_reaction": None}])[0]
    assert lost["trade"]["lag_ms"] is None
    stats = fr.distributions(
        [
            *rows,
            {**rows[0], "moment": "x", "trade": {"lag_ms": -3001}},
            {**rows[0], "event": "second", "trade": {"lag_ms": -3000}},
            lost,
        ],
        "trade",
    )
    assert stats["measured_events"] == 2 and stats["early_events"] == 1
    assert stats["measured_moments"] == 3 and stats["missing_moments"] == 1


def test_daily_entry_and_verified_backfill_preserve_original_artifacts(
    tmp_path, monkeypatch
):
    m, f = candle_case()
    folder = chunk(
        tmp_path,
        [m],
        [f],
        feed(print_at(124000, "2", "SELL"), bbo(125000, "1", ".42", ".52")),
    )
    monkeypatch.setattr(daily, "DATA", tmp_path)
    daily.reduce_all()
    name = folder.name + ".json"
    dest = tmp_path / "reduced" / name
    raw = folder / "book.jsonl.gz"
    original = raw.read_bytes()
    full = json.loads(dest.read_bytes())
    assert (
        full["first_reaction_version"] == 1
        and full["facts"][0]["first_reaction"]["trade"]["received_ms"] == 124000
    )
    text = daily.daily("1970-01-01")
    assert "-4.960" in text and "-3.960" in text and "1/1 (100.0%)" in text
    assert (
        full["first_reaction_counts"]["source_moments"] == 1
        and full["first_reaction_counts"]["quote"]["verified"] == 1
    )
    del full["first_reaction_version"]
    del full["facts"][0]["first_reaction"]
    dest.write_text(json.dumps(full))
    before = dest.read_bytes()
    daily.reduce_all()
    assert dest.read_bytes() == before and raw.read_bytes() == original
    assert (tmp_path / "first_reaction" / name).is_file()
    assert daily.daily("1970-01-01") == text
    (tmp_path / "first_reaction" / name).unlink()
    raw.unlink()  # simulated existing retention policy
    daily.reduce_all()
    assert (
        dest.read_bytes() == before
        and "unavailable_in_legacy_reduction" in daily.daily("1970-01-01")
    )
