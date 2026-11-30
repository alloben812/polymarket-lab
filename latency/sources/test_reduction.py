import gzip
import json

from latency.sources import analyze, daily
from latency.sources.feeds import fact


def market(source="official", **changes):
    return (
        dict(
            condition_id="contract",
            tokens={"Yes": "1", "No": "2"},
            event="event",
            family="test",
            source=source,
            independent=True,
            kind="xtracker",
            fee_rate=0.05,
            delay_s=0,
        )
        | changes
    )


def snapshot(ts, ask="0.5", size="12", bid="0.4"):
    return ts, {
        "event_type": "book",
        "asset_id": "1",
        "asks": [{"price": ask, "size": size}],
        "bids": [{"price": bid, "size": "20"}],
    }


def write_feed(folder, name, rows):
    with gzip.open(folder / (name + ".jsonl.gz"), "wt") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def chunk(tmp_path, markets, facts, book, last=300000):
    folder = tmp_path / "100"
    folder.mkdir()
    (folder / "manifest.json").write_text(
        json.dumps({"start": 100, "markets": markets, "selection": {}})
    )
    (folder / "done.json").write_text(json.dumps({"end": last, "errors": []}))
    write_feed(
        folder,
        "xtracker",
        [dict(t="fact", ms=f["received_ms"], f=f) for f in facts]
        + [dict(t="source_poll", ms=200), dict(t="refused", ms=210, code=429)],
    )
    write_feed(folder, "book", book)
    return folder


def test_two_diagnostic_baselines_for_long_poll_without_inventing_lag():
    m = market()
    f = fact(m, "Yes", None, 100000, "signal", False, 2000)
    row = analyze.evaluate(
        m, f, [snapshot(1000), snapshot(99000, "0.7", "30")], 160001, 160000
    )
    assert row["quality"] == "source_clock_missing_or_outside_60s"
    assert row["lag_ms"] is None and row["paper"] is None
    assert row["poll_interval_ms"] == 98000
    prev, receipt = (
        row["previous_reading_diagnostic"],
        row["receipt_baseline_diagnostic"],
    )
    assert prev["old_ask"] == "0.5" and prev["old_usd_at_receipt"] == 0
    assert receipt["old_ask"] == "0.7" and receipt["old_usd_at_arrival"] == 21
    assert receipt["old_shares_at_arrival"] == 30 and receipt["paper"]["20"]["fee"] > 0
    assert "lag_ms" not in prev and "lag_ms" not in receipt


def test_missing_old_reading_and_fees_still_allow_receipt_depth():
    m = market(delay_s=None, fee_rate=None)
    f = fact(m, "Yes", None, 3000, "signal", False)
    row = analyze.evaluate(m, f, [snapshot(2900)], 5000, 4000)
    assert row["missing_inputs"] == ["delay_s", "fee_rate"]
    assert "previous_reading_diagnostic" not in row
    receipt = row["receipt_baseline_diagnostic"]
    assert receipt["old_shares_at_receipt"] == 12 and receipt["old_usd_at_receipt"] == 6
    assert receipt["old_usd_at_arrival"] is None and receipt["paper"] is None


def test_next_fact_time_is_exclusive():
    m = market()
    f = fact(m, "Yes", 1100, 1200, "first", False)
    row = analyze.evaluate(m, f, [snapshot(1050), snapshot(1450, "0.9")], 1450, 3000)
    assert row["old_usd_at_receipt"] == 6
    assert row["lag_ms"] is None and row["paper"] is None


def test_nested_sources_simultaneous_facts_duplicates_and_coverage(
    tmp_path, monkeypatch
):
    a = market()
    b = market("relay", independent=False, delay_s=None)
    facts = [fact(src, "Yes", 1000, 1200, "same key", False) for src in (a, b)]
    facts += [dict(facts[0], received_ms=1300)]
    books = [
        dict(t="market", ms=ts, e=e)
        for ts, e in [snapshot(900), snapshot(1250, bid="0.42")]
    ]
    folder = chunk(
        tmp_path, [{**a, "sources": [b]}], facts, books + [dict(t="heartbeat", ms=5000)]
    )
    monkeypatch.setattr(daily, "DATA", tmp_path)
    daily.reduce_all()
    reduced = json.loads((tmp_path / "reduced/100.json").read_text())
    assert reduced["markets"] == 1 and len(reduced["facts"]) == 2
    one, two = reduced["facts"]
    assert one["lag_ms"] == two["lag_ms"] == -50
    assert one["paper"]["50"]["shares"] == 12 and two["paper"] is None
    assert reduced["source_activity"]["1970-01-01"]["xtracker"] == {
        "counts": {"fact": 3, "source_poll": 1, "refused": 1},
        "reasons": {"429": 1},
    }
    assert not list(folder.glob("*.gz"))
    report = daily.daily("1970-01-01")
    assert report.count("1 / 1 / 1") == 2 and "source_poll 1" in report
    assert "missing_delay_s 1" in report and "429 1" in report


def test_silence_retroactively_censors_receipt(tmp_path):
    m = market()
    f = fact(m, "Yes", 2800, 2900, "inside silence", False)
    books = [
        dict(t="market", ms=1000, e=snapshot(1000)[1]),
        dict(t="heartbeat", ms=2000),
        dict(t="gap", ms=25000, uncertain_since=2000),
        dict(t="segment", ms=29000),
        dict(t="heartbeat", ms=30000),
    ]
    r = analyze.reduce_chunk(chunk(tmp_path, [m], [f], books))["facts"][0]
    assert r["quality"] == "no_pre_fact_book" and r["old_usd_at_receipt"] is None


def test_daily_keeps_cash_diagnostics_and_marks_legacy_chunk(tmp_path, monkeypatch):
    m = market()
    f = fact(m, "Yes", None, 70000, "crossing", False, 2000)
    folder = chunk(
        tmp_path,
        [m],
        [f],
        [
            dict(t="market", ms=1000, e=snapshot(1000)[1]),
            dict(t="heartbeat", ms=150000),
        ],
    )
    legacy = tmp_path / "101"
    legacy.mkdir()
    (legacy / "done.json").write_text("{}")
    dest = tmp_path / "reduced"
    dest.mkdir()
    (dest / "101.json").write_text(
        json.dumps(dict(start=101, end=3000, families=["test"], facts=[]))
    )
    monkeypatch.setattr(daily, "DATA", tmp_path)
    daily.reduce_all()
    assert (
        json.loads((dest / "101.json").read_text())["source_counters_status"]
        == "unavailable_in_legacy_reduction"
    )
    assert not list(folder.glob("*.gz"))
    report = daily.daily("1970-01-01")
    assert "без сохранённых счётчиков источника — 1" in report
    previous = next(
        line for line in report.splitlines() if "при последнем старом показании" in line
    )
    assert (
        "68000.00" in previous
        and "12.00" in previous
        and "6.00" in previous
        and "0.15" in previous
    )
    assert "source_clock_missing_or_outside_60s 1" in report


def test_one_sided_event_bootstrap_does_not_certify_timing_with_unchecked_precision(
    tmp_path, monkeypatch
):
    rows = []
    for event in range(5):
        m = market(event=str(event), condition_id=str(event))
        for moment in range(6):
            f = fact(m, "Yes", 1000, 1015, str(moment), False, 850)
            rows.append({**f, "quality": "observed", "lag_ms": -20})
    dest = tmp_path / "reduced"
    dest.mkdir()
    (dest / "100.json").write_text(
        json.dumps(dict(start=100, end=3000, families=["test"], facts=rows))
    )
    monkeypatch.setattr(daily, "DATA", tmp_path)
    report = daily.daily("1970-01-01")
    assert "описательный, точность не проверена (95% ДИ [-20.00, -20.00])" in report
    assert "источник раньше" not in report
