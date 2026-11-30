import json

import pytest

from latency.rewards import capture, quoter_capture as q, service, trades


def plans(root, permit=True):
    (root / "quoter").mkdir()
    (root / "trades").mkdir()
    (root / "slots").mkdir()
    service.write_json(root / "campaign.json", dict(start_minute=998, end_minute=1000))
    if permit:
        service.write_json(root / "quoter/campaign.json", dict(start_minute=999))


def read(root, name):
    return json.loads((root / name).read_bytes())


def disallow(*args, **kwargs):
    raise AssertionError("unexpected network or child process")


def test_before_boundary_or_permission_zero_work(tmp_path, monkeypatch):
    plans(tmp_path, False)
    monkeypatch.setattr(q.time, "time", lambda: 999 * 60)
    monkeypatch.setattr(capture.Client, "request", disallow)
    monkeypatch.setattr(service, "observe", disallow)
    monkeypatch.setattr(q, "maybe_trades", disallow)
    client = q.QuoterClient(tmp_path)
    q.cycle(tmp_path, client, None)
    assert (
        read(tmp_path, "quoter/capture-status.json")["state"] == "waiting_for_campaign"
    )
    service.write_json(tmp_path / "quoter/campaign.json", dict(start_minute=999))
    q.cycle(tmp_path, client, None)
    assert (
        read(tmp_path, "quoter/capture-status.json")["state"] == "waiting_for_boundary"
    )
    with pytest.raises(capture.Failure, match="waiting_for_boundary"):
        client.request("books", 999 * 60 + 20)
    q.trade_pass(tmp_path, now=999 * 60)
    assert not list((tmp_path / "slots").iterdir())
    assert not (tmp_path / "quoter/capture-trades.json").exists()
    assert client.requests == 0


def test_shared_receipts_and_resume_without_extending_c12(tmp_path, monkeypatch):
    plans(tmp_path)
    campaign = (tmp_path / "campaign.json").read_bytes()
    monkeypatch.setattr(q.time, "time", lambda: 1001 * 60 + 3)
    monkeypatch.setattr(q, "maybe_trades", lambda root, proc: proc)
    seen = []

    def observed(client, root, tick, now, rate):
        seen.append(tick)
        assert tick == 1001
        return dict(minute=tick, complete=True, book_tokens=104)

    monkeypatch.setattr(service, "observe", observed)
    # Crash after the receipt write, before the separate continuation cursor.
    service.write_json(tmp_path / "slots/1000.json", dict(minute=1000, complete=True))
    client = q.QuoterClient(tmp_path)
    q.cycle(tmp_path, client, None)
    q.cycle(tmp_path, client, None)
    q.cycle(tmp_path, client, None)
    assert seen == [1001]
    assert (tmp_path / "campaign.json").read_bytes() == campaign
    assert (
        not (tmp_path / "coverage.jsonl").exists()
        and not (tmp_path / "status.json").exists()
    )
    assert read(tmp_path, "slots/1001.json")["book_tokens"] == 104
    assert read(tmp_path, "quoter/capture-cursor.json")["last_processed_minute"] == 1001


def test_guards_leave_observable_gaps(tmp_path, monkeypatch):
    plans(tmp_path)
    now = [1000 * 60]
    monkeypatch.setattr(q.time, "time", lambda: now[0])
    monkeypatch.setattr(q, "maybe_trades", lambda root, proc: proc)
    monkeypatch.setattr(capture.Client, "request", disallow)
    monkeypatch.setattr(
        service,
        "exclusion_until",
        lambda at, safety: 65 if int(at // 60) == 1000 else 0,
    )
    monkeypatch.setattr(service, "bytes_used", lambda: service.RECORDER_STOP)
    client = q.QuoterClient(tmp_path)
    q.cycle(tmp_path, client, None)
    assert read(tmp_path, "slots/1000.json")["reason"] == "protected_macro_window"
    now[0] += 60
    service.write_json(tmp_path / "rate.json", dict(until=now[0] + 30, gap=0.25))
    q.cycle(tmp_path, client, None)
    assert read(tmp_path, "slots/1001.json")["reason"] == "rate_limited"
    now[0] += 60
    q.cycle(tmp_path, client, None)
    assert read(tmp_path, "slots/1002.json")["reason"] == "disk_guard"
    (tmp_path / "quoter/STOP").touch()
    now[0] += 60
    q.cycle(tmp_path, client, None)
    assert read(tmp_path, "quoter/capture-status.json")["state"] == "operator_stop"
    with pytest.raises(capture.Failure, match="operator_stop"):
        client.request("books", now[0] + 20)
    (tmp_path / "quoter/STOP").unlink()
    (tmp_path / "refused.json").touch()
    q.cycle(tmp_path, client, None)
    assert read(tmp_path, "quoter/capture-status.json")["state"] == "book_refused"
    assert client.requests == 0


def test_disjoint_trade_handoff_and_refusal(tmp_path, monkeypatch):
    plans(tmp_path)
    monkeypatch.setattr(q.time, "time", lambda: 1003 * 60 + 30)
    monkeypatch.setattr(service, "exclusion_until", lambda now, safety: False)
    service.write_json(
        tmp_path / "quoter/capture-cursor.json", dict(last_processed_minute=1002)
    )
    got = []

    def run(**kw):
        got.append(kw["slot_range"])
        assert kw["permitted"]()
        assert kw["status_path"] == tmp_path / "quoter/capture-trade-detail.json"
        trades.slot_path(tmp_path, kw["slot_range"][0]).touch()

    monkeypatch.setattr(trades, "run", run)
    q.trade_pass(tmp_path)
    assert (
        not got
        and read(tmp_path, "quoter/capture-trades.json")["state"]
        == "waiting_for_c12_trades"
    )
    for i in [998, 999]:
        trades.slot_path(tmp_path, i).touch()
    q.trade_pass(tmp_path)
    q.trade_pass(tmp_path)
    assert got == [(1000, 1003), (1001, 1003)]
    (tmp_path / "trades/refused.json").touch()
    q.trade_pass(tmp_path)
    assert read(tmp_path, "quoter/capture-trades.json")["state"] == "trade_refused"


def test_trade_range_overlap_refused_and_default_stays_immutable(tmp_path, monkeypatch):
    plans(tmp_path)
    with pytest.raises(ValueError, match="overlaps"):
        trades.run(root=tmp_path, slot_range=(999, 1005))
    monkeypatch.setattr(trades.time, "time", lambda: 1007 * 60)
    for i in [998, 999]:
        trades.slot_path(tmp_path, i).touch()
    monkeypatch.setattr(trades.fetch, "connection", disallow)
    trades.run(root=tmp_path)
    assert not list((tmp_path / "trades").glob("100[0-9].json.zst"))
    trades.run(root=tmp_path, slot_range=(1000, 1003), permitted=lambda: False)


def test_new_trade_interval_seals_only_new_minutes(tmp_path, monkeypatch):
    plans(tmp_path)
    now = 1004 * 60 + 30
    cid, token = "0x" + "e" * 64, "1"
    streamed = [
        dict(
            timestamp=t, condition_id=cid, token_id=token, side="BUY", price=0.5, size=2
        )
        for t in (1003 * 60, 1001 * 60, 1000 * 60 + 59, 999 * 60 + 59)
    ]

    class Reader:
        requests = 0

        def request(self, *_, **__):
            self.requests += 1
            return (
                {"data": streamed, "pagination": {"next_cursor": None}},
                now * 1000,
                now * 1000,
            )

    class Stub:
        def close(self):
            pass

    monkeypatch.setattr(trades.time, "time", lambda: now)
    monkeypatch.setattr(trades.fetch, "exclusion_until", lambda *a, **kw: False)
    monkeypatch.setattr(trades, "bytes_used", lambda: 0)
    monkeypatch.setattr(trades.fetch, "connection", Stub)
    monkeypatch.setattr(trades.fetch, "reserve", lambda *a: None)
    monkeypatch.setattr(capture, "Client", Reader)
    monkeypatch.setattr(trades, "market_tokens", lambda r, t: {token: cid})
    trades.run(
        root=tmp_path,
        slot_range=(1000, 1002),
        permitted=lambda: True,
        status_path=tmp_path / "quoter/details.json",
    )
    assert trades.counts(tmp_path, 998, 1004) == ({cid: 2}, {1000, 1001})
    assert read(tmp_path, "quoter/details.json")["requests"] == 1
    assert not (tmp_path / "trades/status.json").exists()
