"""Observe allocated blocks for both dated-records campaigns, even while recorders are paused."""

import argparse
from datetime import UTC, datetime
import fcntl
import json

from latency.disk_policy import DATED_RECORDS_LIMIT
from latency.disk_usage import allocated_bytes
from latency.run import DATA, write_json


THRESHOLD = DATED_RECORDS_LIMIT * 4 // 5
RECEIPT = "dated-quota.json"


def observation(size=None, stamp=None, first=None):
    state = "unknown"
    if size is not None:
        state = "above" if size >= THRESHOLD else "below"
    return dict(
        state=state,
        observed_utc=stamp,
        allocated_bytes=size,
        quota_bytes=DATED_RECORDS_LIMIT,
        threshold_bytes=THRESHOLD,
        first_at_or_above=first,
    )


def read_observation(path):
    value = json.loads(path.read_bytes())
    size, stamp, first = (
        value["allocated_bytes"],
        value["observed_utc"],
        value["first_at_or_above"],
    )
    if size is not None and (type(size) is not int or size < 0):
        raise ValueError("invalid allocated bytes")
    if datetime.fromisoformat(stamp).utcoffset() is None:
        raise ValueError("observation needs a UTC offset")
    if first is not None and (
        type(first["allocated_bytes"]) is not int
        or first["allocated_bytes"] < THRESHOLD
        or datetime.fromisoformat(first["observed_utc"]).utcoffset() is None
    ):
        raise ValueError("invalid first threshold observation")
    return observation(size, stamp, first)


def status(data=DATA):
    try:
        return read_observation(data / "status" / RECEIPT)
    except (OSError, ValueError, KeyError, TypeError):
        return observation()


def observe(data=DATA):
    directory = data / "status"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / RECEIPT
    with (directory / "dated-quota.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # Preserve the first observation across retries, unavailable measurements and later declines.
        try:
            first = read_observation(path)["first_at_or_above"]
        except FileNotFoundError:
            first = None
        try:
            size = allocated_bytes(data / "dated-records")
        except (OSError, RuntimeError):
            size = None
        stamp = datetime.now(UTC).isoformat(timespec="milliseconds")
        reached_now = first is None and size is not None and size >= THRESHOLD
        if reached_now:
            first = dict(observed_utc=stamp, allocated_bytes=size)
        current = observation(size, stamp, first)
        write_json(path, current)
        return dict(current, newly_reached=reached_now)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("observe", "status"))
    command = parser.parse_args().command
    print(json.dumps(observe() if command == "observe" else status(), indent=2))
