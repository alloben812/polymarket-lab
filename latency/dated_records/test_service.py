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
