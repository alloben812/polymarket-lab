import json
import pytest

from latency.clock_quality import ClockSeries, SERVERS, sample_if_due
from latency import clock_quality


def sample(t, lim, mono=None):
    return dict(
        start_ms=t,
        end_ms=t,
        mono_ms=t if mono is None else mono,
        step_ms=0,
        servers={s: dict(offset_ms=-2, uncertainty_ms=lim - 2) for s in SERVERS},
    )


def test_intervals_require_complete_brackets_and_observations():
    points = [sample(0, 20), sample(600000, 20), sample(1200000, 21)]
    clock = ClockSeries(points)
    assert clock.classify(1, 600000) == "within"
    assert clock.classify(0, 1200000) == "over"
    assert clock.classify(1200000, 1200001) == "unknown"
    assert clock.classify(None, 600000) == "unknown"
    assert ClockSeries(points[::2]).classify(1, 1000000) == "unknown"
    assert (
        ClockSeries([sample(0, 2), sample(600000, 3, 600100)]).classify(0, 599999)
        == "unknown"
    )
    points[1]["servers"][SERVERS[0]] = None
    assert ClockSeries(points).classify(14, 17) == "unknown"
    assert "без двух полных ответов или с изменением часов — 1" in ClockSeries(
        points
    ).summary(0, 1200001)


def test_capture_is_idempotent_and_keeps_only_the_two_measured_bounds(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        clock_quality, "observe", lambda _: dict(offset_ms=2, uncertainty_ms=5)
    )
    monkeypatch.setattr(clock_quality.time, "time_ns", lambda: 10_000_000_000)
    sample_if_due(tmp_path)
    sample_if_due(tmp_path)
    files = list(tmp_path.glob("*.json"))
    assert len(files) == 1
    rows = json.loads(files[0].read_text())
    assert set(rows["servers"]) == set(SERVERS)
    assert clock_quality.bound(rows) == pytest.approx(7)
