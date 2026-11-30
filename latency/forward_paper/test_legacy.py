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
