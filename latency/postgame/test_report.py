from contextlib import closing
import json
import sqlite3

import pytest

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


@pytest.mark.parametrize(
    "expiry_offset,gap_since,open_at_cutoff,uncertain_after",
    [
        (-1, None, 0, 0),      # Order expires in the quiet interval before the cutoff.
        (0, None, 1, 0),       # A timer exactly at the cutoff belongs to follow-up.
        (-1, 86398, 1, 1),     # Loss of coverage precedes the timer.
        (-1, 86399, 1, 1),     # A gap takes precedence over a timer at the same instant.
        (-1, 86399.5, 0, 0),   # The timer fired while coverage was still confirmed.
    ],
)
def test_order_expiry_across_day_boundary(
    tmp_path, expiry_offset, gap_since, open_at_cutoff, uncertain_after
):
    from .test_engine import BASE, CELL, delta, row, seeds

    # The six-hour lifetime starts at the signal.
    signal_second = 64800 + expiry_offset
    before = Segment(tmp_path, BASE)
    for event in seeds(lag=signal_second * 1000) + [
        delta(signal_second - 1, ".98", "40"),
        row("heartbeat", 64801),
        row("heartbeat", 86397),
    ]:
        before.put(event["recv_ns"], event["recv_ns"], [event])
    before.seal()
    after = Segment(tmp_path, BASE + DAY + SECOND)
    event = (
        row("heartbeat", 86401)
        if gap_since is None
        else row("gap", 86401, cid=None, reason="no_receipts", since_ns=BASE + int(gap_since * SECOND))
    )
    after.put(event["recv_ns"], event["recv_ns"], [event])
    after.seal()

    doc = replay([before.path, after.path], tmp_path / "expiry.sqlite", days=1)
    day = doc["cells"][CELL]
    followup = doc["cohort_followup"]["cells"][CELL]
    assert day["orders"] == 1 and day["open_orders"] == open_at_cutoff
    assert day["uncertain"] == 0 and float(day["committed_usd"]) == 50 * open_at_cutoff
    assert followup["open_orders"] == 0 and followup["uncertain"] == uncertain_after


def test_print_at_cutoff_retains_original_segment_and_row(tmp_path):
    from .test_engine import BASE, CELL, delta, row, seeds, trade

    path = tmp_path / "report.sqlite"
    seg = Segment(tmp_path, BASE)
    prefix = seeds(lag=86_398_000) + [delta(86397, ".98", "40")]
    for e in prefix:
        seg.put(e["recv_ns"], e["recv_ns"], [e])
    # A confirmed placement is due at T-1 s. Both real rows at T arrive in one frame.
    seg.put(BASE + DAY, BASE + DAY, [row("heartbeat", 86400), trade(86400, ".995", "20")])
    seg.seal()
    result = replay([seg.path], path, days=1)
    assert result["cells"][CELL]["open_orders"] == 1
    assert result["cells"][CELL]["filled_orders"] == 0
    assert result["cohort_followup"]["cells"][CELL]["filled_orders"] == 1
    with closing(sqlite3.connect(path)) as db:
        segment, body = db.execute(
            "SELECT segment,body FROM audit WHERE kind='eligible_print' AND cell=?", (CELL,)
        ).fetchone()
    assert segment == seg.path.name and json.loads(body)["row"] == len(prefix) + 1
