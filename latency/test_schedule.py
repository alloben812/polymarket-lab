"""The market schedule stays separate from agencies and can resume after interruption."""

from copy import deepcopy
from unittest import mock

import pytest
from latency import run


def get_events():
    return run.schedule(run.load_json(run.CALENDAR))


def test_only_owner_reserved_market_windows():
    events = get_events()
    assert [e["id"] for e in events] == ["jolts", "employment", "fomc", "cpi"]
    assert all(e["sides"] == ["market"] for e in events)
    first, *others = events
    assert first["event_slugs"] == ["jolts-job-openings-october-2026"]
    assert [len(e["event_slugs"]) for e in others] == [2, 4, 4]
    with (
        mock.patch("sys.argv", ["run", "watch"]),
        mock.patch.object(run, "watch") as watch,
    ):
        assert run.main() == 3
        watch.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("sides", ["source"]),
        ("event_slugs", ["unmapped"]),
        ("at", "2025-12-01T15:00:00Z"),
    ],
)
def test_fail_closed_on_changed_schedule(field, value):
    calendar = deepcopy(run.load_json(run.CALENDAR))
    calendar["events"][1][field] = value
    with pytest.raises(ValueError):
        run.schedule(calendar)


def test_expired_window_has_no_synthetic_evidence(tmp_path):
    event = get_events()[0]
    with (
        mock.patch("latency.market_capture.capture") as capture,
        mock.patch.object(run.time, "time", return_value=run.utc(event["at"]) + 301),
    ):
        result = run.run_window(event, tmp_path)
    capture.assert_not_called()
    assert result["sides"]["market"]["status"] == "missed_window"
    assert not result["sides"]["market"]["tokens"]
    assert run.load_json(tmp_path / "result.json") == result


def test_resume_writes_pending_then_replaces_row_and_publishes_once_per_revision(
    tmp_path, monkeypatch
):
    event = get_events()[0]
    folder = tmp_path / "data"
    folder.mkdir()
    journal = tmp_path / "coordination"
    (journal / "journal").mkdir(parents=True)
    results = tmp_path / "results.md"
    results.write_text("header\n")
    monkeypatch.setattr(run, "HERE", tmp_path)
    monkeypatch.setattr(run, "RESULTS", results)
    monkeypatch.setattr(run, "JOURNAL", journal)
    event_time = run.utc(event["at"])
    fake = {
        "id": "jolts",
        "at": event["at"],
        "sides": {
            "market": {
                "status": "partial",
                "event_slugs": event["event_slugs"],
                "tokens": {"1": {}},
            }
        },
    }
    run.write_json(folder / "result.json", fake)
    assert run.next_action(event, folder, {}, True) == (event_time + 300, "report")
    messages = []

    def save(repo, branch, paths, message):
        if branch == "journal":
            messages.append(paths[0].read_text())

    monkeypatch.setattr(run, "publish_files", save)
    monkeypatch.setattr(run, "git", lambda *args: "abc")
    monkeypatch.setattr(run, "resolution_snapshot", lambda slug: {"slug": slug})
    with mock.patch.object(run.time, "time", return_value=event_time + 303):
        run.check_result(event, folder, {}, True)
    state = run.load_json(folder / "delivery.json")
    assert run.next_action(event, folder, state, True) == (event_time + 900, "report")
    with mock.patch.object(run.time, "time", return_value=event_time + 900):
        run.check_result(event, folder, state, True)
    assert len(messages) == 1
    assert results.read_text().count("| jolts |") == 1
    assert len(list((tmp_path / "observations").glob("*.md"))) == 1


def test_commit_failure_retries_the_same_frozen_snapshot(tmp_path):
    event = get_events()[0]
    result = {"sides": {"market": {"tokens": {}, "status": "missed_window"}}}
    run.write_json(tmp_path / "result.json", result)
    state = {}
    with (
        mock.patch.object(run, "resolution_snapshot") as gamma,
        mock.patch.object(run, "report", side_effect=OSError),
    ):
        with pytest.raises(OSError):
            run.check_result(event, tmp_path, state, True)
        gamma.assert_not_called()
    restored = run.load_json(tmp_path / "delivery.json")
    assert restored["needs_report"]
    with (
        mock.patch.object(run, "resolution_snapshot") as gamma,
        mock.patch.object(run, "report"),
    ):
        run.check_result(event, tmp_path, restored, True)
        gamma.assert_not_called()
    assert restored["checked_at"] == state["checked_at"]
    assert run.next_action(event, tmp_path, restored, True) is None


def test_clock_intersects_integer_second_bounds(monkeypatch):
    from latency import market_clock
    from io import BytesIO

    def sample(request, **kwargs):
        assert request.get_header("User-agent") == "release-timing-probe/1.0 (market data research)"
        body = BytesIO(b"100")
        body.headers = {"CF-Cache-Status": "DYNAMIC"}
        return body

    values = iter((100010, 100030, 100220, 100250, 100620, 100650, 100950, 100980))
    monkeypatch.setattr(market_clock, "urlopen", sample)
    monkeypatch.setattr(market_clock.time, "time_ns", lambda: next(values) * 1_000_000)
    monkeypatch.setattr(market_clock.time, "sleep", lambda _: None)
    assert market_clock.measure_clock()["local_minus_clob_ms"] == [-50, 30]


def test_arm_registers_public_service_with_local_state(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    monkeypatch.setattr(run, "DATA", tmp_path)
    monkeypatch.setattr(run.sys, "platform", "darwin")
    with mock.patch.object(
        run.subprocess,
        "run",
        side_effect=[CompletedProcess([], 113), CompletedProcess([], 0)],
    ) as proc:
        run.arm_market()
    config = run.plistlib.loads((tmp_path / "market-watcher.plist").read_bytes())
    assert config["ProgramArguments"][-2:] == ["watch-market", "--publish"]
    assert config["KeepAlive"] == {"SuccessfulExit": False}
    assert proc.call_args.args[0][1] == "bootstrap"
    with mock.patch.object(
        run.subprocess, "run", return_value=CompletedProcess([], 0)
    ) as proc:
        run.arm_market()
        assert proc.call_count == 1
