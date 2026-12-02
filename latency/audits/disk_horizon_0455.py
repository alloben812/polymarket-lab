"""Compare the observed disk forecasts with the second-day reporting cutoffs."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

from latency.audits.disk_horizon_0226 import END_NS as FIRST_NS
from latency.audits.disk_horizon_0226 import report
from latency.run import DATA

END_NS = 1796187322967304000
CUTOFFS = {
    "paper_a": "2026-12-02T22:11:00+00:00",
    "paper_b_v": "2026-12-03T00:00:00+00:00",
    "sport_5_11": "2026-12-03T03:14:01.531592+00:00",
}


def comparison(root=DATA):
    uri = (root / "disk-observations.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        times = db.execute(
            "SELECT ns FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns",
            (FIRST_NS, END_NS),
        ).fetchall()
    if not times or times[0][0] != FIRST_NS or times[-1][0] != END_NS:
        raise ValueError("Required observations are missing")

    observations = []
    for (ns,) in times:
        result = report(root, end_ns=ns)
        scenarios = result["scenarios_at_unchanged_net_growth"]
        before_cutoff = {}
        for name, cutoff in CUTOFFS.items():
            deadline = datetime.fromisoformat(cutoff)
            before_cutoff[name] = [
                row["baseline_hours"]
                for row in scenarios
                if datetime.fromisoformat(row["projected_guard_utc"]) < deadline
            ]
        observations.append(
            {
                "observed_utc": result["observed_utc"],
                "earliest_guard_utc": min(
                    row["projected_guard_utc"] for row in scenarios
                ),
                "baseline_hours_with_guard_before_cutoff": before_cutoff,
            }
        )

    return {
        "last_observation": result,
        "remaining_to_guard_bytes": result["guard_bytes"] - result["allocated_bytes"],
        "remaining_to_limit_bytes": result["limit_bytes"] - result["allocated_bytes"],
        "second_day_cutoffs_utc": CUTOFFS,
        "observations": observations,
    }


if __name__ == "__main__":
    print(json.dumps(comparison(), indent=2))
