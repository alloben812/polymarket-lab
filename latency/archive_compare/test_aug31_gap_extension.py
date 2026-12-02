from contextlib import nullcontext

import pytest

from . import aug31_gap_extension as extension


@pytest.mark.parametrize(
    "trades,expected,observed", [([], 88, False), ([0], 28, True), ([12, 50], 40, True)]
)
def test_first_recovery_ends_the_gap(monkeypatch, trades, expected, observed):
    def coverage(hour):
        return {
            "hour": hour,
            "categories": {"crypto": {}},
            "published_categories": ["crypto"],
            "input_bundle_sha256": extension.INPUT_SHA256,
            "minutes_with_trades": list(range(32)) if hour.endswith("06") else trades,
        }

    def quotes(windows, categories):
        assert categories == ["crypto"]
        assert windows[0] == ("2026-08-31T06", range(32, 60))
        assert windows[1] == ("2026-08-31T07", range(expected - 28))
        return {"minutes_with_quotes": sum(len(span) for _, span in windows)}

    monkeypatch.setattr(extension, "hour_coverage", coverage)
    monkeypatch.setattr(extension, "gap_quote_counts", quotes)
    monkeypatch.setattr(extension, "transfer_lock", lambda _: nullcontext())
    result = extension.report(7)
    assert result["verified_minutes"] == expected
    assert bool(result["first_observed_recovery"]) == observed
    if observed:
        assert result["first_observed_recovery"] == result["verified_to_exclusive"]
        assert result["latest_possible_recovery"] == result["first_observed_recovery"]
