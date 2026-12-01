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
