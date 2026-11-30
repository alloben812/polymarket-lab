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
        capture_errors={},
    )


def test_prior_reported_without_an_intent_resumes_capture(tmp_path, monkeypatch):
    monkeypatch.setattr(legacy, "DATA", tmp_path)
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(legacy, "prepare", lambda: runtime)
    run = tmp_path / "runs" / "runtime" / "old"
    run.mkdir(parents=True)
    (run / "b6-evidence.json").write_text(json.dumps(b6_report()))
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
            (run / "b6-evidence.json").write_text(json.dumps(b6_report(intent=intent)))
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
