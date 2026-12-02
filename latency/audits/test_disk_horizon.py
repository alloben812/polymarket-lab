from contextlib import closing

from latency.audits.disk_horizon_0226 import report
from latency.disk_usage import DAY, TOLERANCE, database


def test_missing_daily_observation_preserves_shorter_forecasts(tmp_path):
    end = 2 * DAY
    with closing(database(tmp_path)) as db:
        db.executemany(
            "INSERT INTO observations VALUES (?, ?, 1000000, 1)",
            [
                (end - DAY - TOLERANCE - 1, 0),
                (end - DAY // 2, 100_000_000),
                (end - DAY // 4, 200_000_000),
                (end, 300_000_000),
            ],
        )
        db.commit()

    result = report(tmp_path, end_ns=end)
    scenarios = result["scenarios_at_unchanged_net_growth"]
    assert [(r["baseline_hours"], r["bytes_per_day"]) for r in scenarios] == [
        (6, 400_000_000), (12, 400_000_000)
    ]
    assert result["unavailable_baselines"] == [
        {"baseline_hours": 24, "reason": "missing_comparable_observation"}
    ]
