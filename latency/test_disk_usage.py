import os

import pytest

from latency import disk_usage as usage


def insert(db, instant, size):
    db.execute("insert into observations values(?,?,?,0)", (instant, size, 10**12))
    return db.execute("select * from observations where ns=?", (instant,)).fetchone()


def test_partial_late_and_full_daily_observations(tmp_path):
    db = usage.database(tmp_path)
    try:
        start = 10 * usage.DAY
        r = insert(db, start, 1000)
        assert usage.assessment(db, r)["above_daily_threshold"] is None
        r = insert(db, start + usage.DAY - 1, 5_000_001_000)
        assert usage.assessment(db, r)["state"] == "less_than_24h"
        r = insert(db, start + usage.DAY + usage.TOLERANCE + 1, 5_000_001_000)
        current = usage.assessment(db, r)
        assert (
            current["state"] == "missing_comparable_observation"
            and current["above_daily_threshold"] is None
        )
    finally:
        db.close()


def test_real_denominator_strict_threshold_and_negative_growth(tmp_path):
    db = usage.database(tmp_path)
    try:
        start = 12 * usage.DAY
        amount = 1_000_000_000
        insert(db, start, amount)
        window = usage.DAY + usage.TOLERANCE
        at_limit = usage.DAILY_REPORT_THRESHOLD * window // usage.DAY
        row = insert(db, start + window, amount + at_limit)
        report = usage.assessment(db, row)
        d = report["daily_comparison"]
        assert d["elapsed_seconds"] == 88_200 and d["net_change_bytes"] == at_limit
        assert d["net_change_bytes_per_24h"] == usage.DAILY_REPORT_THRESHOLD
        assert report["above_daily_threshold"] is False
        row = insert(db, start + window + usage.DAY, amount)
        assert usage.assessment(db, row)["daily_comparison"]["net_change_bytes"] < 0
    finally:
        db.close()


def test_alert_transitions_and_readonly_history(
    tmp_path, monkeypatch
):
    start = 50 * usage.DAY
    samples = iter([start, start + usage.DAY, start + usage.DAY + usage.DAY // 96])
    sizes = iter([100, usage.DAILY_REPORT_THRESHOLD + 101, 4_000_000_100])
    monkeypatch.setattr(usage.time, "time_ns", lambda: next(samples))
    monkeypatch.setattr(usage, "allocated_bytes", lambda path: next(sizes))
    assert not usage.observe(tmp_path)["new_threshold_exceedance"]
    assert usage.observe(tmp_path)["new_threshold_exceedance"]
    assert not usage.observe(tmp_path)["new_threshold_exceedance"]
    history = usage.history(2, tmp_path)
    assert (
        history[0]["above_daily_threshold"] and history[1]["state"] == "less_than_24h"
    )


def test_allocated_blocks_count_hardlinked_tape_once(tmp_path):
    tape = tmp_path / "raw"
    tape.write_bytes(os.urandom(192 * 1024))
    before = usage.allocated_bytes(tmp_path)
    os.link(tape, tmp_path / "preserved")
    assert abs(usage.allocated_bytes(tmp_path) - before) < 8192


@pytest.mark.parametrize("previously_above", [True, False], ids=["above", "below"])
def test_growth_alert_after_missing_daily_comparison(
    tmp_path, monkeypatch, previously_above
):
    start = 50 * usage.DAY
    quarter_hour = usage.DAY // 96
    # On day two, 00:30 and 01:00 have comparable readings; 00:45 has none.
    times = iter(
        [start, start + 4 * quarter_hour]
        + [start + usage.DAY + n * quarter_hour for n in (2, 3, 4)]
    )
    high = 100 + 2 * usage.DAILY_REPORT_THRESHOLD
    sizes = iter([100, 100, high if previously_above else 100, high, high])
    monkeypatch.setattr(usage.time, "time_ns", lambda: next(times))
    monkeypatch.setattr(usage, "allocated_bytes", lambda root: next(sizes))
    readings = [usage.observe(tmp_path) for _ in range(5)]
    assert [r["above_daily_threshold"] for r in readings] == [
        None,
        None,
        previously_above,
        None,
        True,
    ]
    assert [r["new_threshold_exceedance"] for r in readings] == [
        False,
        False,
        previously_above,
        False,
        not previously_above,
    ]
