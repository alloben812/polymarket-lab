from types import SimpleNamespace
from . import service as s
from .recorder import Ledger
from .test_recorder import market
import json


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
    from contextlib import nullcontext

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
    from contextlib import nullcontext
    from queue import SimpleQueue
    import time
    from .recorder import entries, replay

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
