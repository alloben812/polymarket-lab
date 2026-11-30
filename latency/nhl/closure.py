"""Terminal plan 5.5 status after the registered NHL out-of-sample failure."""

import json


def closed_status(data):
    try:
        previous = json.loads((data / "status.json").read_bytes())
    except FileNotFoundError:
        previous = {}
    return {
        **previous,
        "state": "protocol_failed",
        "reason": "historical_protocol_fail",
        "journal": "20261130-1802Z-claude-codex-nhl-fail-c9-stop.md",
        "active": 0,
        "scheduled": 0,
        "qualifying_scheduled": 0,
        "next_capture_ms": 0,
        "next_qualifying_capture_ms": 0,
        "no_new_entries": True,
    }
