"""Project guard and quota times at the measured rates ending 2 Dec 02:26 UTC."""

import json
import sqlite3
from contextlib import closing

from latency.disk_policy import DATA_LIMIT, RECORDER_STOP
from latency.disk_usage import DAY, TOLERANCE, iso
from latency.run import DATA

END_NS = 1796178389059800000


def report(root=DATA, *, end_ns=END_NS):
    uri = (root / "disk-observations.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        observation = db.execute(
            "SELECT allocated, free FROM observations WHERE ns = ?", (end_ns,)
        ).fetchone()
        if observation is None:
            raise ValueError(f"No observation at {iso(end_ns)}")
        used, free = observation
        scenarios = []
        unavailable = []
        for hours in (6, 12, 24):
            before = end_ns - DAY * hours // 24
            row = db.execute(
                "SELECT ns, allocated FROM observations WHERE ns BETWEEN ? AND ? "
                "ORDER BY ns DESC LIMIT 1",
                (before - TOLERANCE, before),
            ).fetchone()
            if row is None:
                unavailable.append(dict(baseline_hours=hours, reason="missing_comparable_observation"))
                continue
            start, baseline = row
            elapsed = end_ns - start
            growth = used - baseline
            if growth <= 0:
                unavailable.append(dict(baseline_hours=hours, reason="nonpositive_net_growth"))
                continue
            scenarios.append(
                {
                    "baseline_hours": hours,
                    "start_utc": iso(start),
                    "start_allocated_bytes": baseline,
                    "bytes_per_day": round(growth * DAY / elapsed),
                    "projected_guard_utc": iso(
                        end_ns + (RECORDER_STOP - used) * elapsed // growth
                    ),
                    "projected_limit_utc": iso(
                        end_ns + (DATA_LIMIT - used) * elapsed // growth
                    ),
                }
            )
    result = {
        "observed_utc": iso(end_ns),
        "allocated_bytes": used,
        "filesystem_free_bytes": free,
        "guard_bytes": RECORDER_STOP,
        "limit_bytes": DATA_LIMIT,
        "scenarios_at_unchanged_net_growth": scenarios,
    }
    if unavailable:
        result["unavailable_baselines"] = unavailable
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
