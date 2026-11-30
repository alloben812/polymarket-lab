from datetime import UTC, datetime
import json

import pytest
from . import quoter_variants as variants
from .quoter_selection import read_snapshot
from .test_quoter_selection import ASOF, TICK, data, fixture, save


def test_registered_future_hour_and_unchanged_plan(tmp_path):
    start = int(datetime(2026, 12, 1, 0, 0, tzinfo=UTC).timestamp() // 60)
    (tmp_path / "campaign.json").write_text('{"start_minute":123}')
    paths = variants.campaigns(tmp_path)
    assert paths["A"][1] == {"start_minute": 123}
    for variant in ["B", "V"]:
        path, rule = paths[variant]
        assert (
            rule["strategy"] == variant
            and rule["start_minute"] == start
            and rule["budget_per_model"] == 200
        )
        assert path.parent == tmp_path / "variants"
    assert variants.campaigns(tmp_path) == paths
    (paths["B"][0] / "campaign.json").write_text(
        json.dumps({"start_minute": start - 1})
    )
    with pytest.raises(ValueError, match="registration"):
        variants.campaigns(tmp_path)


def test_filters_use_raw_mid_with_inclusive_endpoints_and_observed_temperature_family(
    tmp_path,
):
    temp, sport, missing = fixture("a"), fixture("b"), fixture("c")
    temp[1].update(
        tags=["weather", "daily-temperature"], slug="highest-temperature-in-tokyo"
    )
    sport[1].update(tags=["sports", "soccer"], sportsMarketType="moneyline")
    path = save(tmp_path, data(temp, sport, missing))
    rows = read_snapshot(path, TICK, ASOF, families=True)["markets"]
    assert rows["a"]["family"] == "weather-temperature" and not variants.qualifies(
        rows["a"], "B"
    )
    assert variants.qualifies(rows["b"], "B")
    assert rows["c"]["family"] == "unknown-metadata" and not variants.qualifies(
        rows["c"], "B"
    )
    for value in (0, 0.1, 0.9, 1):
        assert variants.qualifies({"mid": value, "adjusted_mid": 0.5}, "V")
    for value in (None, 0.1005, 0.8995, -1, float("nan")):
        assert not variants.qualifies({"mid": value, "adjusted_mid": 0.01}, "V")
    assert "family" not in read_snapshot(path, TICK, ASOF)["markets"]["a"]
