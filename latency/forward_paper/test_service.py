import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from latency.forward_paper import service
from latency.forward_paper.minute_io import minute_files, read_minute
from latency.forward_paper.rules import RuleGate


def test_configure_future_session_without_switching_current_writer(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(service, "DATA", tmp_path)
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(service, "ms", lambda: 101)
    first = service.Journal()
    assert first.codec == "gzip6"
    monkeypatch.setattr(service.sys, "argv", ["service", "codec", "zstd12"])
    service.main()
    assert capsys.readouterr().out.strip() == "zstd12"
    for t in (60_001, 120_001, 60_002):
        first.emit({"ts_ms": t})
    first.close()
    monkeypatch.setattr(service, "ms", lambda: 102)
    second = service.Journal()
    assert second.codec == "zstd12"
    for t in (60_003, 120_003, 60_004):
        second.emit({"ts_ms": t})
    second.close()
    rows = {}
    for path in minute_files(raw):
        with read_minute(path) as stream:
            rows[path.name] = [json.loads(line)["ts_ms"] for line in stream]
    assert rows == {
        "1.101.jsonl.gz": [60_001, 60_002],
        "2.101.jsonl.gz": [120_001],
        "1.102.jsonl.zst": [60_003, 60_004],
        "2.102.jsonl.zst": [120_003],
    }


def test_corrupt_preference_cannot_start_a_writer(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA", tmp_path)
    (tmp_path / "minute-codec").write_text("invalid")
    with pytest.raises(ValueError, match="unknown minute codec"):
        service.Journal()


def test_release_priority_stops_network_before_the_request():
    t = service.PROTECTED[0][0]
    with (
        patch.object(service.time, "time", return_value=t),
        patch.object(service, "build_opener") as opener,
    ):
        with pytest.raises(RuntimeError):
            service.guarded_request("https://clob.polymarket.com/books", [])
        opener.assert_not_called()


def test_same_millisecond_change_or_missing_watermark_is_censored():
    receiver = SimpleNamespace(
        books=SimpleNamespace(confirmed=12), gaps={}, books_at=lambda m, t: {"price": t}
    )
    assert service.Run.covered_books_at(receiver, {}, 11) is None
    receiver.books_at = lambda m, t: {"price": 1}
    assert service.Run.covered_books_at(receiver, {}, 11) == {"price": 1}
    assert service.Run.covered_books_at(receiver, {}, 12) is None


def test_registration_absent_and_preregistration_cannot_assign_day_zero(tmp_path):
    gate = RuleGate(tmp_path, lambda *args, **kwargs: None)
    assert gate.dates(1) == {}
    receiver = SimpleNamespace(rule_gate=gate)
    assert service.Run.staged(receiver, {"lead": 1}, 1)["study_period"] == "preliminary"


def test_archive_closures_apply_before_registration(tmp_path):
    gate = RuleGate(tmp_path, lambda *args, **kwargs: None)
    assert [n for n in (1, 2, 3) if gate.allowed(n)] == [3]


def test_source_for_new_asset_is_remembered_across_restart(tmp_path):
    from latency.forward_paper.rules import DAY
    from latency.forward_paper.test_universe import event, market
    from latency.forward_paper.universe import market_row

    e = event("eth-updown", ("crypto", "up-or-down"))
    e["title"] = "Ethereum Up or Down - November 30"
    raw = dict(market(), outcomes='["Up","Down"]', resolutionSource="eth-source")
    m = market_row(3, e, raw)
    assert m["eligible"]
    gate = RuleGate(tmp_path, lambda *a, **kw: None)
    gate.registration.write_text(
        '{"3":{"approved_ms":1,"registered_ms":2,"day0_ms":86400000}}'
    )
    gate.check(m, DAY)
    other = dict(
        m,
        condition_id="btc",
        asset="BTC",
        rules=dict(m["rules"], resolutionSource="btc-source"),
    )
    gate.check(other, 2 * DAY)
    assert gate.allowed(3)
    changes = []
    gate = RuleGate(tmp_path, lambda kind, now, **row: changes.append((kind, row)))
    gate.check(
        dict(other, rules=dict(other["rules"], resolutionSource="new-source")),
        2 * DAY + 1,
    )
    assert not gate.allowed(3)
    assert [r["field"] for kind, r in changes if kind == "rule_change"] == [
        "resolutionSource"
    ]
