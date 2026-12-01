from latency.postgame.capture import Segment
from latency.postgame.report import DAY, SECOND, replay


def test_window_starts_with_first_book_and_stops_before_anniversary(tmp_path):
    t = 555 * SECOND
    seg = Segment(tmp_path, t)
    for when, row in [
        (t, {"kind": "heartbeat"}),
        (t + SECOND, {"kind": "book", "condition_id": "absent"}),
        (t + DAY, {"kind": "heartbeat"}),
        (t + SECOND + DAY, {"kind": "last_trade_price", "condition_id": "absent"}),
    ]:
        seg.put(when, when, [row])
    seg.seal()
    report = replay([seg.path], tmp_path / "report.sqlite", days=1)
    assert report["elapsed_window_complete"]
    assert report["calendar_days"] == 1
    assert report["capture"]["prints"] == 0
    assert report["confirmed_socket_hours"] == 0
    assert len(report["cells"]) == 8
    assert report["losing_fill_evidence"] == []


def test_late_outcome_and_new_market_after_window(tmp_path):
    from .test_engine import BASE, CELL, book, delta, market, row, seeds, trade
    events = seeds() + [
        delta(250, ".98", "40"), trade(310, ".995", "20"),
        row("heartbeat", 86399),
        row("settlement", 86401, winner_token="mB", closed_ms=(BASE + DAY - 2 * SECOND) // 1_000_000),
    ]
    late = market("late")
    late["recv_ns"] = BASE + DAY + 2 * SECOND
    events.extend([late, book(86402, "lateA"), book(86402, "lateB", [[".001","40"]], [[".005","10"]]),
                   delta(86680, ".98", "40", "lateA"), row("heartbeat", 86710)])
    seg = Segment(tmp_path, BASE)
    for event in events:
        seg.put(event["recv_ns"], event["recv_ns"], [event])
    seg.seal()
    r = replay([seg.path], tmp_path / "calc.sqlite", days=1)
    assert r["elapsed_window_complete"]
    assert r["cells"][CELL]["fills_awaiting_outcome"] == 1
    assert not r["cells"][CELL]["result_final"]
    cohort = r["cohort_followup"]
    assert cohort["cells"][CELL]["orders"] == 1
    assert cohort["cells"][CELL]["losses"] == 1
    assert float(cohort["cells"][CELL]["settled_net_usd"]) == -9.95
    assert cohort["cells"][CELL]["result_final"]
    assert any(x["cell"] == CELL for x in cohort["losing_fill_evidence"])
