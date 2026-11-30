import hashlib, json
import pytest
from . import service, source
from .engine import assess, HOUR


def test_pins_and_first_central_hour():
    assert source.hours()[0] == "2026-10-04T14" and len(source.hours()) == 1048


def test_unverified_pilot_waits_and_replays_same_index(tmp_path, monkeypatch):
    from . import catalog

    hours = ["2026-10-04T14", "2026-09-06T03"]
    monkeypatch.setattr(source, "hours", lambda: hours)
    monkeypatch.setattr(source, "disk", lambda *_: None)
    monkeypatch.setattr(service, "permitted", lambda *_: None)
    monkeypatch.setattr(service, "report", lambda *a, **kw: None)
    state = {"revision": None, "waits": 0}
    monkeypatch.setattr(catalog, "revision", lambda root: state["revision"])

    def sleep(_):
        state["waits"] += 1
        if state["waits"] == 3:
            state["revision"] = "verified"

    monkeypatch.setattr(service.time, "sleep", sleep)
    called = []

    def collect(root, w, h, pos):
        called.append((pos, h))
        return dict(
            index=pos,
            hour=h,
            events=[],
            status="ok" if state["revision"] else "partial",
        )

    monkeypatch.setattr(service, "collection", collect)
    service.run(tmp_path)
    assert called == [(0, hours[0]), (0, hours[0]), (1, hours[1])]
    assert (
        json.loads((tmp_path / "diagnostics" / f"{hours[0]}.json").read_bytes())[
            "status"
        ]
        == "partial"
    )
    assert json.loads((tmp_path / "status.json").read_bytes())["processed_hours"] == 2
    service.run(tmp_path)
    assert len(called) == 3


def test_resolved_opening_is_a_barrier_without_market_resolved_row():
    from .test_engine import prints

    m = dict(start_ms=0, cid="cid", match_id="event", rate=0.05, winner=1)
    tape = [
        dict(rt=t, ts=v, ord=o, px=p, kind="last_trade_price", token=0)
        for t, v, o, p in prints()
    ]
    parts = [
        dict(
            hour_start=h,
            opening={},
            resolved_opening=(h == 0),
            rows=[r for r in tape if h <= r["rt"] < h + HOUR],
        )
        for h in [-HOUR, 0, HOUR]
    ]
    result = assess(m, parts, 0, collected_until=HOUR + 800000)
    assert result and all(
        r["resolved"] and not r["entry_attempted"] and not r["filled"] for r in result
    )


def test_unknown_bbo_censors_the_entry_and_counts_the_intent():
    from .test_engine import prints

    m = dict(start_ms=0, cid="cid", match_id="event", rate=0.05, winner=1)
    tape = [
        dict(rt=t, ts=v, ord=o, px=p, kind="last_trade_price", token=0)
        for t, v, o, p in prints()
    ]
    tape.append(
        dict(
            rt=204000,
            ts=204000,
            ord=0,
            token=0,
            kind="book",
            bids=[(0.45, 20)],
            asks=[(0.55, 20)],
        )
    )
    parts = [
        dict(
            hour_start=h, opening={}, rows=[r for r in tape if h <= r["rt"] < h + HOUR]
        )
        for h in [-HOUR, 0, HOUR]
    ]
    result = assess(m, list(reversed(parts)), 0, collected_until=HOUR + 800000)
    assert all(
        r["reason"] == "missing_quote"
        and r["entry_attempted"]
        and r["v_hold"] is None
        and not r["filled"]
        for r in result
    )


def test_sample_separation_and_nonbinary_exclusion():
    def market(cid, ins, winner, outcome_status):
        return dict(
            cid=cid,
            match_id=cid + "-match",
            start_ms=14,
            in_sample=ins,
            outcome_status=outcome_status,
            winner=winner,
        )

    cohort = {
        k: market(k, ins, won, status)
        for k, ins, won, status in (
            ("A", False, 0, "binary"),
            ("B", True, 1, "binary"),
            ("C", True, None, "nonbinary"),
            ("D", False, None, "missing"),
            ("E", True, 0, "binary"),
        )
    }
    rows = [dict(market_id=k, match_id=k + "-match", start_ms=14) for k in "ABC"]
    # E is a scheduled zero-event match with no central trade.
    args = (cohort, set("ABCD"), set(cohort), {c: None for c in "ABC"}, rows)
    oos = service.sample_rows(*args, in_sample=False)
    ins = service.sample_rows(*args, in_sample=True)
    assert [x["market_id"] for x in oos["events"]] == ["A"]
    assert [x["market_id"] for x in ins["events"]] == ["B"]
    assert oos["markets"] == ["A", "D"] and ins["markets"] == ["B"]
    assert oos["unverified_outcomes"] == ["D"] and not ins["unverified_outcomes"]
    assert ins["missing_outcomes"] == ["C"] and not oos["missing_outcomes"]
    assert [x["match_id"] for x in ins["matches"]] == ["B-match", "E-match"]


def test_known_prior_turnover_and_football_reads():
    assert service.prior_reads("2026-10-01T19") == ["season_turnover"]
    assert "football_audit_neighbor" in service.prior_reads("2026-09-05T20")
    assert service.prior_reads("2026-10-04T14") == []
