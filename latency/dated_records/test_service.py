from contextlib import nullcontext
import json
from queue import SimpleQueue
import time
from types import SimpleNamespace

import pytest

from . import service as s
from .recorder import Ledger, entries, replay
from .test_recorder import market


def test_macro_permanent_refusal_and_90second_pause(tmp_path, monkeypatch):
    home = tmp_path / "recorder"
    home.mkdir()
    t = s.exclusion_until.__globals__["RELEASES"][-1]
    assert s.net_hold(tmp_path, t - 640) == "protected_macro_window"
    monkeypatch.setattr(s, "DATA", tmp_path)
    fake = lambda n: SimpleNamespace(
        response=SimpleNamespace(status_code=n, headers={"Retry-After": "120"})
    )
    s.record_http_status(home, fake(429), 0)
    assert (
        s.net_hold(tmp_path, 119) == "rate_pause" and s.net_hold(tmp_path, 121) is None
    )
    s.record_http_status(home, fake(403), 122)
    assert s.net_hold(tmp_path, 200000) == "ws_host_refused"
    (tmp_path / "STOP").touch()
    assert s.net_hold(tmp_path, 125) == "operator_stop"


def test_catalog_replacement_and_gap_accounting_per_study(tmp_path):
    r = s.Runner(tmp_path)
    p = tmp_path / "catalog.json"
    assert not r.composition().markets and r.catalog_error == "missing_catalog"
    p.write_text(json.dumps({"schema_version": 1, "markets": [market()]}))
    r.u = r.composition()
    r.l = Ledger(r.u)
    r.subscribed = {0, 1}
    r.start_segment(100, 101)
    r.l.ingest(102, [["s", 0, 10, [], []]])
    r.close_gap(102)
    r.status("streaming", True)
    state = s.read(r.prog)
    assert state["by_study"]["RND2-04"]["seeded_markets"] == 1
    assert state["by_study"]["RND2-04"]["two_sided_markets"] == 0
    assert state["by_study"]["RND2-02"]["subscribed_assets"] == 0
    r.close_segment("disconnect", 102)
    r.gap(102, "lost", False)
    r.gap(102, "lost", False)
    r.close_gap(112)
    g = [json.loads(line) for line in (r.home / "gaps.jsonl").read_text().splitlines()]
    assert (
        len([x for x in g if x["kind"] == "gap_start" and x["reason"] == "lost"]) == 1
    )
    assert g[-1]["since_ns"] == 102 and g[-1]["end_ns"] == 112
    p.write_text(json.dumps({"schema_version": 1, "markets": []}))
    assert not r.composition().markets


def test_protected_window_after_handshake_sends_no_subscription(tmp_path, monkeypatch):
    class Socket:
        def send(self, payload):
            raise AssertionError("protected window allowed traffic")

    runner = s.Runner(tmp_path)
    monkeypatch.setattr(s, "connect", lambda *a, **kw: nullcontext(Socket()))
    monkeypatch.setattr(runner, "guard", lambda: "protected_macro_window")
    assert runner.socket() == "protected_macro_window"
    assert runner.seg is None


def test_transport_owns_one_claim_per_process_and_saves_actual_receive_clock(
    tmp_path, monkeypatch
):
    r = s.Runner(tmp_path)
    (tmp_path / "catalog.json").write_text(
        json.dumps({"schema_version": 1, "markets": [market()]})
    )
    r.u = r.composition()
    r.l = Ledger(r.u)

    class Socket:
        receipts = SimpleQueue()
        outgoing = []

        def send(self, frame):
            self.outgoing.append(frame)

        def recv(self, **_):
            self.wall = time.time_ns()
            self.mono = time.monotonic_ns()
            self.receipts.put((self.wall, self.mono))
            r.stop = True
            return json.dumps(
                dict(
                    event_type="book",
                    asset_id="10",
                    market=market()["condition_id"],
                    timestamp="1700000000000",
                    bids=[],
                    asks=[],
                )
            ).encode()

    socket = Socket()
    monkeypatch.setattr(s, "connect", lambda *a, **kw: nullcontext(socket))
    monkeypatch.setattr(r, "guard", lambda: None)
    assert r.socket() == "operator_stop"
    r.close_segment("operator_stop")
    assert (
        json.loads(socket.outgoing[0])["assets_ids"] == ["10", "11"]
        and len(socket.outgoing) == 1
    )
    frames = [
        x for x in entries(next((r.home / "segments").glob("*.zst"))) if x[0] == "frame"
    ]
    assert frames[0][1:3] == [socket.wall, socket.mono] and r.last_data == socket.wall
    assert replay(r.home, "10", socket.wall)["bids"] == []


@pytest.mark.parametrize(
    ("wall_delta", "mono_delta", "rejected"),
    [
        (-1, 1, True),  # wall moved backwards
        (251_000_001, 1_000_000, True),  # difference above 250 ms
        (15 * s.S + 1, 15 * s.S + 1, True),  # silence above 15 s
        (251_000_000, 1_000_000, False),  # exactly 250 ms is accepted
        (15 * s.S, 15 * s.S, False),  # exactly 15 s is accepted
    ],
)
def test_receipt_clock_rejection_preserves_last_accepted_frame(
    tmp_path, monkeypatch, wall_delta, mono_delta, rejected
):
    runner = s.Runner(tmp_path)
    (tmp_path / "catalog.json").write_text(
        json.dumps({"schema_version": 1, "markets": [market()]})
    )
    monkeypatch.setattr(runner, "guard", lambda: None)
    wall, mono = 120 * s.S, 10 * s.S
    first = (wall + s.S, mono + s.S)
    second = (first[0] + wall_delta, first[1] + mono_delta)
    clock = [wall, mono]
    monkeypatch.setattr(s.time, "time_ns", lambda: clock[0])
    monkeypatch.setattr(s.time, "monotonic_ns", lambda: clock[1])

    class Socket:
        def __init__(self):
            self.receipts = SimpleQueue()
            self.frames = iter([first, second])

        def send(self, payload):
            pass

        def recv(self, **kwargs):
            pair = next(self.frames)
            self.receipts.put(pair)
            clock[:] = [max(clock[0], pair[0]), pair[1]]
            runner.stop = pair == second
            if pair == first:
                return b"pong"
            return json.dumps(
                dict(
                    event_type="book",
                    asset_id="10",
                    market=market()["condition_id"],
                    timestamp="1700000000000",
                    bids=[],
                    asks=[],
                )
            ).encode()

    monkeypatch.setattr(s, "connect", lambda *a, **kw: nullcontext(Socket()))
    runner.run()
    journal = [
        json.loads(line)
        for line in (runner.home / "gaps.jsonl").read_bytes().splitlines()
    ]
    marker = journal[-1]
    diagnostics = runner.home / "receipt-clock-rejections.jsonl"
    (segment,) = (runner.home / "segments").glob("*.zst")
    recorded = list(entries(segment))
    assert [
        (kind, t, m) for kind, t, m, _ in recorded if kind in {"heartbeat", "frame"}
    ] == (
        [("heartbeat", *first)]
        if rejected
        else [("heartbeat", *first), ("frame", *second)]
    )
    confirmed = first[0] if rejected else second[0]
    why = "stream_receipt_clock_or_silence" if rejected else "operator_stop"
    assert recorded[-1][0] == "end" and recorded[-1][3] == dict(
        confirmed_ns=confirmed, reason=why
    )
    assert runner.last_confirmed == marker["since_ns"] == confirmed
    assert runner.last_data == (None if rejected else second[0])
    assert marker["kind"] == "gap_start" and marker["reason"] == why
    if rejected:
        assert json.loads(diagnostics.read_bytes()) == dict(
            kind="receipt_clock_rejection",
            session_ns=wall,
            previous_is_session_start=False,
            previous_wall_ns=first[0],
            previous_monotonic_ns=first[1],
            rejected_wall_ns=second[0],
            rejected_monotonic_ns=second[1],
        )
    else:
        assert not diagnostics.exists()
