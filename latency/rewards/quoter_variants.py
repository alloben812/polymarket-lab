"""Prospective C-13 accounts from the coordinator's 2026-11-30 23:32 UTC request."""

from datetime import UTC, datetime
import json
from latency.run import write_json

START = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() // 60)
RULE = "20261130-2332Z-claude-codex-rewards-tests-results-and-paper-accounts.md"
STRATEGIES = ("B", "V")
DESCRIPTIONS = {
    "B": "exclude weather-temperature at hourly selection; unknown family cannot qualify",
    "V": "hourly public YES best bid/ask midpoint <= 0.10 or >= 0.90, endpoints inclusive",
}


def account_home(home, strategy):
    return home if strategy == "A" else home / "variants" / strategy


def campaigns(home):
    out = {}
    for name in ("A", *STRATEGIES):
        dest = account_home(home, name)
        plan = dest / "campaign.json"
        if name in STRATEGIES:
            fixed = dict(
                strategy=name,
                start_minute=START,
                budget_per_model=200,
                rule=RULE,
                selection=DESCRIPTIONS[name],
            )
            if not plan.exists():
                dest.mkdir(parents=True, exist_ok=True, mode=0o700)
                write_json(plan, fixed)
            elif json.loads(plan.read_bytes()) != fixed:
                raise ValueError(f"paper campaign {name} differs from its registration")
        out[name] = (dest, json.loads(plan.read_bytes()))
    return out


def qualifies(row, strategy):
    if strategy == "B":
        return row.get("family") not in (
            None,
            "",
            "unknown-metadata",
            "weather-temperature",
        )
    if strategy == "V":
        mid = row.get("mid")
        return mid is not None and (0 <= mid <= 0.10 or 0.90 <= mid <= 1)
    raise ValueError("unknown account strategy")
