from concurrent.futures import Future
import gzip
import json
import threading

from latency.nhl import capture, service


def event(slug="nhl-cbj-pit", date="2026-12-01T00:00:00Z", kind="moneyline"):
    e = dict(slug=slug, gameId=1, startTime=date)
    row = dict(
        id="11",
        conditionId="0x123",
        sportsMarketType=kind,
        question="A vs B",
        outcomes='["A","B"]',
        clobTokenIds='["2","1"]',
        closed=False,
        secondsDelay=1,
    )
    return e, row


def test_pinned_start_and_exhibition():
    e, m = event()
    v = service.select(e, m)
    assert v["qualifying"] and list(v["tokens"].values()) == ["2", "1"]
    assert not service.select(*event(date="2026-11-30T22:00:00Z"))
    assert not service.select(*event(kind="spreads"))
    assert not service.select(*event("nba-nhl"))
    assert not service.select(*event(service.WARMUP, "2026-11-30T18:00:00Z"))[
        "qualifying"
    ]


def test_settlement_identity_and_price():
    e, m = event()
    v = service.select(e, m)
    m.update(closed=True, outcomePrices='["0.00","1.00"]')
    assert capture.gamma_winner(m, v) == "1"
    assert not capture.gamma_winner(dict(m, umaResolutionStatus="proposed"), v)
    assert not capture.gamma_winner(dict(m, outcomePrices=["0.001", "0.999"]), v)
    assert not capture.gamma_winner(dict(m, clobTokenIds=["1", "2"]), v)
    a = dict(event_type="market_resolved", market="0x123", winning_asset_id="2")
    assert capture.ws_winner([a], v) == "2"
    assert not capture.ws_winner(dict(a, market="0x404"), v)
    assert not capture.ws_winner(dict(a, winning_asset_id="3"), v)


def test_schedule_records_at_exact_start_and_marks_protected(tmp_path, monkeypatch):
    v = service.select(*event())
    now = v["start_ms"] - service.PRE - 1
    monkeypatch.setattr(service, "ms", lambda: now)
    monkeypatch.setattr(service, "discover", lambda _: {"11": v})
    monkeypatch.setattr(service, "local_usage", lambda: 0)
    monkeypatch.setattr(service, "PROTECTED", [])
    s = service.Supervisor(tmp_path)

    def launch(f, market, folder, stop, note):
        assert market["market_id"] == "11"
        return Future()

    monkeypatch.setattr(s.pool, "submit", launch)
    s.tick()
    info = capture.load(tmp_path / "status.json")
    assert info["state"] == "waiting" and info["next_capture_ms"] == now + 1
    now += 1
    s.tick()
    assert capture.load(tmp_path / "status.json")["active"] == 1
    monkeypatch.setattr(service, "PROTECTED", [(now / 1000, now / 1000 + 10)])
    s.tick()
    assert s.stops["11"].is_set()
    assert capture.load(tmp_path / "status.json")["state"] == "protected"


def test_limits_and_backoff_survive_restart(tmp_path, monkeypatch):
    clock = service.FIRST
    monkeypatch.setattr(service, "ms", lambda: clock)
    monkeypatch.setattr(service, "local_usage", lambda: 0)
    monkeypatch.setattr(service, "PROTECTED", [])
    monkeypatch.setattr(service, "discover", lambda _: {"11": service.select(*event())})
    s = service.Supervisor(tmp_path)
    s.limited(429)
    assert capture.load(tmp_path / "rate.json")["multiplier"] == 2
    s.limited(429)
    assert capture.load(tmp_path / "rate.json")["multiplier"] == 2
    s.tick()
    assert capture.load(tmp_path / "status.json")["state"] == "rate_limited"
    clock += 60_001
    service.persist(tmp_path / "decision.json", dict(filled=14, net_usd=-150.0))
    s.tick()
    assert capture.load(tmp_path / "status.json")["no_new_entries"]
    service.persist(tmp_path / "decision.json", dict(filled=14, net_usd=-149.0))
    s = service.Supervisor(tmp_path)
    s.tick()
    assert capture.load(tmp_path / "status.json")["state"] == "stopped"
    assert not s.futures


def test_record_raw_snapshots_deltas_trades_and_resolution(tmp_path, monkeypatch):
    e, m = event()
    v = service.select(e, m)
    initial = [
        dict(
            event_type="book",
            asset_id="2",
            bids=[{"price": ".2", "size": "8"}],
            asks=[],
        )
    ]
    delta = dict(
        event_type="price_change",
        price_changes=[dict(asset_id="2", price=".2", size="0", side="BUY")],
    )
    trade = dict(event_type="last_trade_price", asset_id="2", price=".4", size="3")
    best = dict(event_type="best_bid_ask", asset_id="2", best_bid=".1", best_ask=".4")
    win = dict(event_type="market_resolved", market="0x123", winning_asset_id="2")
    messages = [initial, delta, trade, best, win]
    from queue import SimpleQueue

    class Socket:
        def __init__(self):
            self.receipts = SimpleQueue()
            self.index = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def send(self, msg):
            assert json.loads(msg) == dict(
                type="market", assets_ids=["2", "1"], custom_feature_enabled=True
            )

        def recv(self, **kwargs):
            self.receipts.put(
                (
                    (service.FIRST - service.PRE) * 1_000_000 + self.index,
                    10 + self.index,
                )
            )
            item = messages[self.index]
            self.index += 1
            return json.dumps(item).encode()

    monkeypatch.setattr(capture, "connect", lambda *a, **kw: Socket())
    capture.record(v, tmp_path, threading.Event(), lambda x: None)
    rows = []
    for path in sorted((tmp_path / "tape").glob("*.jsonl.gz")):
        with gzip.open(path, "rt") as f:
            rows.extend(map(json.loads, f))
    frames = [row for row in rows if row["kind"] == "frame"]
    assert [row["payload"] for row in frames] == messages
    assert [row["monotonic_ns"] for row in frames] == list(range(10, 15))
    assert capture.load(tmp_path / "resolution.json")["winning_asset_id"] == "2"
    assert capture.load(tmp_path / "progress.json")["frames"] == 5


def test_retired_service_entrypoints_preserve_archive(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(service, "DATA", tmp_path)
    original = b'{"frames":6428,"state":"waiting","scheduled":6,"active":1}'
    (tmp_path / "status.json").write_bytes(original)
    for mode in ("arm", "watch", "status"):
        monkeypatch.setattr(service.sys, "argv", ["service", mode])
        service.main()
        out = json.loads(capsys.readouterr().out)
        assert out["frames"] == 6428 and out["state"] == "protocol_failed"
        assert out["active"] == out["scheduled"] == out["qualifying_scheduled"] == 0
        assert out["next_capture_ms"] == out["next_qualifying_capture_ms"] == 0
        assert out["no_new_entries"]
    assert (tmp_path / "status.json").read_bytes() == original


def test_retired_scoring_commands_do_not_write(tmp_path):
    import subprocess
    import sys

    for mode in ("--watch", "--update"):
        r = subprocess.run(
            [sys.executable, "-m", "latency.nhl.replay", "--data", str(tmp_path), mode],
            cwd=service.ROOT,
            check=True,
            capture_output=True,
            timeout=5,
        )
        assert json.loads(r.stdout)["reason"] == "historical_protocol_fail"
        assert not list(tmp_path.iterdir())
