from datetime import datetime, timezone

import pytest

from latency.forward_paper.engine import Engine
from tools.forward_verdict import paper

END = int(datetime(2026, 12, 1, 17, tzinfo=timezone.utc).timestamp() * 1000)
TD = END - 10000


def market(lead=3):
    return {
        "condition_id": "cid",
        "slug": "test-market",
        "event": "sample-event",
        "lead": lead,
        "tokens": {"Up": "u", "Down": "d"} if lead == 1 else {"Yes": "u", "No": "d"},
        "eligible": True,
        "start_ms": END - 300000 if lead == 1 else END + 1_000_000,
        "end_ms": END,
        "cluster": {1: "cid", 2: "345", 3: "BTC 2026-12-01"}[lead],
        "rules": {"feeSchedule": {"rate": 0.05 if lead == 1 else 0.01}},
        "min_order_sizes": {"u": 5, "d": 5},
    }


def pair(ask=".96", bid=".93", size="20"):
    return {
        "u": {"asks": [[ask, size]], "bids": [[bid, "10"]]},
        "d": {"asks": [[".09", "30"]], "bids": [[".04", "20"]]},
    }


def test_lead_three_independent_verdict_matches_trigger_not_execution(tmp_path):
    log = []
    e = Engine(tmp_path / "paper.sqlite", log.append)
    m = market()
    assert e.offer(m, pair(bid=".929"), TD) is None
    assert log[-1]["status"] == "not_by_book"
    assert e.offer(m, pair(bid=".93"), TD + 1) == TD + 2001
    assert e.offer(m, pair(), TD + 2) is None
    captured = []

    def get_at(market_dict, target):
        captured.append((market_dict["condition_id"], target))
        b = pair()
        b["u"]["asks"] = [[".965", 300], [".96", 3], [".95", 2], [".94", 100]]
        b["u"]["bids"] = [[".70", 10]]
        return b

    assert e.settle_due(TD + 2000, get_at) == 0
    assert e.settle_due(TD + 5000, get_at) == 1
    row = log[-1]
    assert row["status"] == "filled" and captured == [("cid", TD + 2001)]
    assert paper.book_violations(row) == [] and row["ask_at_trigger"] == ".96".replace(
        ".", "0.", 1
    )
    sh, cost = paper._fill(row, 3)
    assert sh > 10 and cost > 10
    assert e.offer(m, pair(), TD + 6000) is None


def test_price_range_exit_permanent_after_miss_only(tmp_path):
    log = []
    e = Engine(tmp_path / "db", log.append)
    m = market()
    e.offer(m, pair(ask=".98", bid=".97"), TD)
    assert log[-1]["status"] == "not_by_price"
    e.offer(m, pair(), TD + 1)
    assert e.settle_due(TD + 2001, lambda m, t: pair(ask=".97")) == 1
    assert log[-1]["status"] == "missed"
    assert (
        e.offer(m, pair(bid=".90"), TD + 2050) is None
        and log[-1]["status"] == "not_by_book"
    )
    assert (
        e.offer(m, pair(ask=".949", bid=".94"), TD + 4000) is None
        and log[-1]["reason"] == "ask_left_range_after_trigger"
    )
    assert e.offer(m, pair(), TD + 6000) is None


def test_below_min_one_shot_mention_multilevel_fee_and_restart(tmp_path):
    log = []
    path = tmp_path / "db"
    m = market(2)
    b = pair()
    b["d"] = {"bids": [], "asks": [[".6", 20]]}
    e = Engine(path, log.append)
    assert e.offer(m, b, TD) == TD + 2000
    e.db.close()
    e = Engine(path, log.append)
    assert e.pending() == [(m, TD + 2000)]
    b["d"]["asks"] = [[".60", 3], [".95", 1], [".99", 40]]
    e.settle_due(TD + 2000, lambda m, t: b)
    assert log[-1]["status"] == "below_min" and log[-1]["shares"] == "0"
    assert e.offer(m, b, TD + 3000) is None
    # Another market, with enough shown size to fill across two levels.
    m = dict(m, condition_id="cid2")
    b["d"]["asks"] = [[".60", 6], [".95", 7]]
    e.offer(m, b, TD + 3000)
    e.settle_due(TD + 5000, lambda m, t: b)
    row = log[-1]
    shares, cost = paper._fill(row, 2)
    assert (
        row["status"] == "filled"
        and len(row["fill_levels"]) == 2
        and cost > 10
        and shares > 10
    )


def test_gap_never_becomes_purchase_or_retry_after_restart(tmp_path):
    log = []
    e = Engine(tmp_path / "db", log.append)
    m = market()
    b = pair()
    e.offer(m, b, TD)
    b["u"]["received_ms"] = TD + 2001
    e.settle_due(TD + 2005, lambda _, t: b)
    assert log[-1]["type"] == "gap" and log[-1]["start_ms"] == TD + 2000
    e.db.close()
    e = Engine(tmp_path / "db", log.append)
    assert e.offer(m, pair(), TD + 3000) is None


def test_alternate_btc_delays_independent_of_primary_and_retry(tmp_path):
    log = []
    e = Engine(tmp_path / "db", log.append)
    m = market(1)

    def offer(t):
        candidate = {
            "side": "Up",
            "s": t // 1000 - 1,
            "limit": 0.98,
            "t0": m["start_ms"] // 1000,
            "t_d": t,
        }
        return e.offer(m, pair(), t, candidate, 1.1)

    assert offer(TD) == TD + 1100
    e.settle_due(TD + 1500, lambda _, t: pair(ask=".99") if t == TD + 1100 else pair())
    assert [(r["lane"], r["status"]) for r in log] == [
        ("lag_0.5s", "filled"),
        ("paper", "missed"),
    ]
    assert offer(TD + 1500) == TD + 2600
    e.settle_due(TD + 2700, lambda m, t: pair())
    assert [(r["lane"], r["status"]) for r in log[-2:]] == [
        ("lag_2s", "filled"),
        ("paper", "filled"),
    ]
    paper._fill(log[-1], 1)
    assert offer(TD + 3000) is None


def test_durable_emit_on_restart_and_monotone_state(tmp_path):
    def broken(r):
        raise OSError("disk offline")

    db = tmp_path / "db"
    e = Engine(db, broken)
    e.offer(market(), pair(), TD)
    with pytest.raises(OSError):
        e.settle_due(TD + 2000, lambda m, t: pair())
    e.db.close()
    log = []
    e = Engine(db, log.append)
    assert e.pending() == []
    e.settle_due(TD + 2100, lambda m, t: pytest.fail("already filled"))
    assert len(log) == 1 and log[0]["status"] == "filled"
    e.flush()
    assert len(log) == 1


def test_guarded_window_and_unknown_minimum(tmp_path):
    log = []
    e = Engine(tmp_path / "db", log.append)
    m = market()
    assert e.offer(m, pair(), END) is None and not log
    m.pop("min_order_sizes")
    e.offer(m, pair(), TD)
    e.settle_due(TD + 2000, lambda m, t: pair())
    assert log[-1]["reason"] == "missing_clob_min_order_size"


@pytest.mark.parametrize("pending_at_activation", [True, False])
def test_formal_ticket_independent_of_legacy_preliminary_state(
    tmp_path, pending_at_activation
):
    import json

    db = tmp_path / "paper.sqlite"
    log = []
    e = Engine(db, log.append)
    old = market(3)
    e.offer(old, pair(), TD)
    # An actual old pending envelope did not carry a period in either payload.
    key, body = e.db.execute("SELECT key,row FROM paper_pending").fetchone()
    payload = json.loads(body)
    payload.pop("study_period")
    e.db.execute(
        "UPDATE paper_pending SET row=? WHERE key=?", (json.dumps(payload), key)
    )
    e.db.commit()
    if not pending_at_activation:
        e.settle_due(TD + 2000, lambda m, t: pair())
    e.db.close()
    e = Engine(db, log.append)
    period = f"formal-{TD + 1}"
    formal = dict(old, study_period=period)
    assert e.offer(formal, pair(), TD + 3000) == TD + 5000
    e.settle_due(TD + 5000, lambda m, t: pair())
    assert [(r["study_period"], r["status"]) for r in log] == [
        ("preliminary", "filled"),
        (period, "filled"),
    ]
    assert (
        len({r["id"] for r in log}) == 2 and e.offer(formal, pair(), TD + 6000) is None
    )


def test_same_timestamp_in_distinct_period_does_not_share_seen_ids(tmp_path):
    log = []
    e = Engine(tmp_path / "db", log.append)
    m = market(3)
    e.offer(m, pair(bid=".90"), TD)
    e.offer(dict(m, study_period=f"formal-{TD}"), pair(bid=".90"), TD)
    assert len(log) == 2 and len({r["id"] for r in log}) == 2
