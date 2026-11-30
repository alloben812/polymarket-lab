import hashlib
import json
import subprocess
import sys

import pytest

from latency.forward_paper import legacy


@pytest.mark.parametrize(
    ("method", "url", "allowed"),
    [
        ("GET", "https://gamma-api.polymarket.com/events/slug/btc-updown-5m-123", True),
        (
            "GET",
            "https://gamma-api.polymarket.com/markets/slug/btc-updown-5m-123",
            True,
        ),
        ("GET", "https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT", True),
        ("POST", "https://clob.polymarket.com/books", True),
        ("POST", "https://clob.polymarket.com/order", False),
        ("GET", "https://example.net/markets/slug/btc-updown-5m-123", False),
        ("GET", "http://gamma-api.polymarket.com/events/slug/btc-updown-5m-123", False),
        (
            "GET",
            "https://forged@gamma-api.polymarket.com/events/slug/btc-updown-5m-123",
            False,
        ),
    ],
)
def test_requests(method, url, allowed):
    assert legacy.permitted(method, url) is allowed


@pytest.mark.parametrize("status", [403, 429, 451])
def test_persistent_refusal_blocks_all_restarts(tmp_path, monkeypatch, status):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    legacy.refuse(status)
    legacy.refuse(429)
    sentinel = json.loads((tmp_path / "refusal.json").read_text())
    assert sentinel["http_status"] == status
    assert legacy.run_guarded(["unexpected"], tmp_path) == "refused"
    legacy.service()
    assert json.loads((tmp_path / "status.json").read_text())["phase"] == "refused"


def test_protected_window_or_disk_limit_never_starts_subprocess(tmp_path, monkeypatch):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    monkeypatch.setattr(legacy, "exclusion_until", lambda *args, **kwargs: 100)
    assert legacy.run_guarded(["unexpected"], tmp_path) == "protected_window"
    monkeypatch.setattr(legacy, "exclusion_until", lambda *args, **kwargs: 0)
    monkeypatch.setattr(legacy, "bytes_used", lambda: legacy.SPACE_LIMIT)
    assert legacy.run_guarded(["unexpected"], tmp_path) == "disk_guard"


def test_verified_windows_are_unique_and_require_equivalent_clean_replay():
    def r(matches, valid, slugs):
        return {
            "matches": matches,
            "validated_and_sealed": valid,
            "full_5m_windows_with_official_resolution": slugs,
            "clock_evidence": {"windows": {slug: {"binance": True} for slug in slugs}},
        }

    assert legacy.qualified_windows(
        [
            r(True, True, ["x"]),
            r(True, True, ["x", "y"]),
            r(False, True, ["z"]),
            r(True, False, ["q"]),
        ]
    ) == {"x", "y"}


def test_both_patches_materialize_and_paper_cli_loads(tmp_path, monkeypatch):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    runtime = legacy.prepare()
    assert runtime == legacy.prepare()
    assert json.loads((runtime / "config.json").read_text()) == {
        "btc_windows_minutes": [5]
    }
    assert not list((runtime / "live").glob("order*.py"))
    result = subprocess.check_output(
        [sys.executable, "-m", "live.paper", "--help"], cwd=runtime, text=True
    )
    assert "follow" in result and "replay" in result
    assert (runtime / "live/capture_clock.py").is_file()


def b6_report(count=12, intent=False):
    slugs = [f"btc-updown-5m-{i}" for i in range(count)]
    return dict(
        matches=True,
        validated_and_sealed=True,
        full_5m_windows_with_official_resolution=slugs,
        strict_depth_percent_by_outcome={
            slug: {"Up": 90, "Down": 95} for slug in slugs
        },
        live_rule_reached_intent=intent,
        clock_evidence=dict(
            windows={slug: dict(binance=True, ntp="within") for slug in slugs},
            observed_intent_with_binance=intent,
            continuous_no_intent_48h=False,
            decision_reasons={},
            decision_seconds=0,
            recorded_feed_seconds=7200,
            outcome={},
        ),
        capture_errors={},
    )


def store_report(run, report):
    report = dict(report)
    clock = report.pop("clock_evidence")
    primary = json.dumps(report)
    (run / "b6-evidence.json").write_text(primary)
    clock = dict(
        clock, version=3, b6_sha256=hashlib.sha256(primary.encode()).hexdigest()
    )
    (run / "b6-clock-131.json").write_text(json.dumps(clock))


def test_prior_reported_without_an_intent_resumes_capture(tmp_path, monkeypatch):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(legacy, "prepare", lambda: runtime)
    run = tmp_path / "runs" / "runtime" / "old"
    run.mkdir(parents=True)
    store_report(run, b6_report())
    status = tmp_path / "status.json"
    status.write_text(
        json.dumps(
            {"phase": "reported", "observed_intent": False, "resolved_windows": 12}
        )
    )

    def capture(cmd, cwd, *, is_capture):
        state = json.loads(status.read_text())
        assert is_capture and state["phase"] == "recording"
        assert state["resolved_windows"] == 12 and not state["b6_accepted"]
        assert state["reason"] == "no_observed_live_intent"
        return "protected_window"

    monkeypatch.setattr(legacy, "run_guarded", capture)
    legacy.service()
    assert json.loads(status.read_text())["phase"] == "protected_window"


@pytest.mark.parametrize(
    "intent,expected", [(False, "collecting_more"), (True, "reported")]
)
def test_post_replay_b6_requires_both_sample_and_live_intent(
    tmp_path, monkeypatch, intent, expected
):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(legacy, "prepare", lambda: runtime)
    run = tmp_path / "runs" / "runtime" / "recorded"
    run.mkdir(parents=True)
    (run / "status.json").write_text('{"state":"complete"}')

    def offline(cmd, cwd):
        if "_report" in cmd:
            store_report(run, b6_report(intent=intent))
        return "ok"

    monkeypatch.setattr(legacy, "run_guarded", offline)
    legacy.service()
    state = json.loads((tmp_path / "status.json").read_text())
    assert state["phase"] == expected and state["b6_accepted"] is intent


def test_failed_or_missing_depth_evidence_cannot_pass_b6_with_an_intent():
    good = b6_report(intent=True)
    assert legacy.acceptance([good, dict(good, matches=False)])[0] == "needs_review"
    assert (
        legacy.acceptance([dict(good, strict_depth_percent_by_outcome={})])[0]
        == "needs_review"
    )
    assert legacy.acceptance([b6_report(count=11, intent=True)])[0] == "collecting_more"


def test_old_supervisor_report_command_records_validation_and_current_verdict(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    runtime = legacy.prepare()
    run = tmp_path / "runs" / runtime.name / "recorded"
    replay = tmp_path / "replay"
    for output in (run / "paper", replay):
        output.mkdir(parents=True)
        (output / "daily.json").write_text(
            '{"utc_days":{},"resolved_full_btc_windows":[],"stop_reason":"duration"}'
        )
        (output / "decisions.jsonl").touch()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "latency.forward_paper.legacy",
            "_report",
            runtime,
            run,
            replay,
        ],
        cwd=legacy.ROOT,
        check=True,
    )
    validation = json.loads((run / "validation.json").read_bytes())
    report = json.loads((run / "b6-evidence.json").read_bytes())
    assert (
        validation["records"] == 0 and validation["errors"] == report["capture_errors"]
    )
    assert report["matches"] and not report["validated_and_sealed"]
    summary_path = tmp_path / "assessments" / (runtime.name + ".json")
    summary = json.loads(summary_path.read_bytes())
    assert summary["runs"] == ["recorded"] and summary["phase"] == "needs_review"
    assert summary["b6_accepted"] is False


def test_legacy_needs_review_is_reassessed_without_starting_a_capture(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    monkeypatch.setattr(legacy, "prepare", lambda: tmp_path / "runtime")
    run = tmp_path / "runs" / "runtime" / "recorded"
    run.mkdir(parents=True)
    (run / "b6-evidence.json").write_text(
        json.dumps(dict(b6_report(intent=True), matches=False))
    )
    status = tmp_path / "status.json"
    status.write_text('{"phase":"needs_review","run":"recorded"}')
    monkeypatch.setattr(
        legacy, "run_guarded", lambda *a, **kw: pytest.fail("unexpected subprocess")
    )
    legacy.service()
    summary = json.loads((tmp_path / "assessments/runtime.json").read_bytes())
    assert summary["phase"] == "needs_review" and summary["runs"] == ["recorded"]
    assert json.loads(status.read_bytes())["b6_accepted"] is False


def test_only_clock_warnings_continue_capture_without_counting_bad_windows_or_intent(
    tmp_path,
):
    runs = tmp_path / "runs" / "runtime"
    run = runs / "first"
    (run / "paper").mkdir(parents=True)
    errors = {"clock_over_20ms": 13}
    report = dict(
        b6_report(intent=True), capture_errors=errors, validated_and_sealed=False
    )
    (run / "b6-evidence.json").write_text(json.dumps(report))
    (run / "validation.json").write_text(json.dumps(dict(errors=errors, records=900)))
    (run / "status.json").write_text('{"state":"complete"}')
    (run / "paper" / "daily.json").write_text('{"stop_reason":"duration"}')
    phase, evidence, _ = legacy.save_assessment(runs)
    assert phase == "collecting_more" and evidence["resolved_windows"] == 0
    assert evidence["observed_windows_including_clock_warnings"] == 12
    assert not evidence["observed_intent"] and not evidence["b6_accepted"]
    assert evidence["reason"] == "missing_binance_calibration"
    clock = report["clock_evidence"]
    for window in clock["windows"].values():
        window["ntp"] = "over"
    store_report(run, report)
    phase, evidence, _ = legacy.save_assessment(runs)
    assert phase == "reported" and evidence["resolved_windows"] == 12
    assert evidence["resolved_windows_without_ntp_warnings"] == 0
    # Revert to the originally uncovered interval for the mixed-run cases below.
    (run / "b6-clock-131.json").unlink()
    mixed_errors = dict(errors, missing_ordinal=1)
    for reported, validated in ((errors, mixed_errors), (mixed_errors, mixed_errors)):
        (run / "b6-evidence.json").write_text(
            json.dumps(dict(report, capture_errors=reported))
        )
        (run / "validation.json").write_text(
            json.dumps(dict(errors=validated, records=900))
        )
        assert legacy.save_assessment(runs)[0] == "needs_review"
    (run / "b6-evidence.json").write_text(json.dumps(report))
    (run / "validation.json").write_text(json.dumps(dict(errors=errors, records=900)))
    tail = run / "minute.gz.open"
    tail.touch()
    assert legacy.save_assessment(runs)[0] == "needs_review"
    tail.unlink()
    (runs / "second").mkdir()
    store_report(runs / "second", b6_report(intent=False))
    assert legacy.save_assessment(runs)[1]["reason"] == "no_observed_live_intent"
    store_report(runs / "second", b6_report(intent=True))
    assert legacy.save_assessment(runs)[0] == "reported"
    (run / "b6-evidence.json").write_text(json.dumps(dict(report, matches=False)))
    assert legacy.save_assessment(runs)[0] == "needs_review"
