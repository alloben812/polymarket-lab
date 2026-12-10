"""Publish the panel feed in the working branch without including anyone else's edits."""

import argparse
from collections import deque
import csv
from datetime import UTC, datetime
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time

from latency import panel_feed
from latency.panel_plan import REF as PLAN_REF
from latency.run import DATA, JOURNAL, ROOT, write_json

BRANCH = "codex/release-race"
ARTIFACT = "latency/codex-status.json"
INTERVAL = 600
REF = "refs/heads/" + BRANCH
TITLE = "Refresh the Mac coordinator task feed"


def public_hourly_series(data):
    folder = data / "rewards/hourly_pool_share"
    status = panel_feed.read_json(folder / "status.json", {})
    path = folder / "hourly.csv"
    # Two definitions per hour. The owner can download the full series on the Mac.
    measures = ("empty", "best", "half")
    try:
        with path.open(newline="", encoding="utf-8") as f:
            tail = deque(csv.DictReader(f), maxlen=96)
    except FileNotFoundError:
        return None
    rows = []
    for r in tail:
        row = {k: r[k] for k in ("hour_utc", "mode", "window_state")}
        for k in ("elapsed_minutes", "recorded_minutes", "market_minutes"):
            row[k] = int(r[k])
        for measure in measures:
            row[measure + "_n"] = int(r[measure + "_n"])
            for suffix in ("_share", "_rate_weighted"):
                k = measure + suffix
                row[k] = float(r[k]) if r[k] else None
        rows.append(row)
    as_of = None
    if rows:
        from latency.rewards.hourly_pool_share import START, iso

        last = rows[-1]
        hour = int(panel_feed.moment(last["hour_utc"]).timestamp() // 60)
        # In the first bin elapsed_minutes starts at the registered 20:45 UTC.
        start = START if last["window_state"] == "partial_start" else hour
        as_of = iso(start + last["elapsed_minutes"])
    return {
        "cohort_count": status.get("cohort_count"),
        "cohort_sha256": status.get("cohort_sha256"),
        "first_minute_utc": status.get("first_minute_utc"),
        "as_of_utc": as_of,
        "max_hours_in_feed": 48,
        "rows": rows,
    }


def git(root, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=check,
        text=True,
        capture_output=True,
        timeout=25,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"},
    )


def remote_head(root):
    value = git(root, "ls-remote", "--exit-code", "origin", REF).stdout.split()
    if len(value) != 2 or value[1] != REF:
        raise RuntimeError("remote branch unavailable")
    return value[0]


def refresh_input(repo, tracking_ref):
    branch = tracking_ref.removeprefix("refs/remotes/origin/")
    try:
        git(
            repo,
            "fetch",
            "--quiet",
            "--no-tags",
            "--no-write-fetch-head",
            "origin",
            f"refs/heads/{branch}:{tracking_ref}",
            check=False,
        )
    except subprocess.TimeoutExpired:
        pass  # The panel can still serve the last fetched revision.


def publish(root=ROOT, data=DATA, journal=JOURNAL):
    state_dir = data / "status"
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file = state_dir / "publisher.json"
    with (state_dir / "publisher.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "already publishing"
        prior = panel_feed.read_json(state_file, {})
        if git(root, "branch", "--show-current").stdout.strip() != BRANCH:
            raise RuntimeError("working branch changed")
        local = git(root, "rev-parse", "HEAD").stdout.strip()
        remote = remote_head(root)
        if local != remote:
            # Only retry a commit previously made by this publisher. Never push
            # an unrelated commit, rewrite remote history or switch the checkout.
            if prior.get("pending_commit") != local or prior.get("parent") != remote:
                raise RuntimeError(
                    "waiting for working and published revisions to match"
                )
            git(root, "push", "origin", local + ":" + REF)
            write_json(
                state_file,
                dict(
                    published_utc=panel_feed.timestamp(datetime.now(UTC)), commit=local
                ),
            )
            return "retried"
        path = root / ARTIFACT
        if (
            not git(
                root, "ls-files", "--error-unmatch", "--", ARTIFACT, check=False
            ).returncode
            == 0
        ):
            raise RuntimeError("tracked feed has not been initialized")
        already_dirty = git(
            root, "diff", "--quiet", "HEAD", "--", ARTIFACT, check=False
        ).returncode
        if already_dirty and (
            not path.is_file()
            or prior.get("prepared_sha256")
            != hashlib.sha256(path.read_bytes()).hexdigest()
        ):
            raise RuntimeError("feed has unpublished manual edits")
        if not already_dirty:
            refresh_input(root, PLAN_REF)
            refresh_input(journal, panel_feed.REMOTE)
            payload = panel_feed.build(data=data, journal=journal, repo=root)
            if not payload["tasks"] and not payload["journal"]["last_read_utc"]:
                raise RuntimeError("panel inputs unavailable")
            from latency.rewards.panel_candidates import build_candidates

            payload["reward_candidates"] = build_candidates(data / "rewards")
            if series := public_hourly_series(data):
                payload["reward_pool_share_hourly"] = series
            body = (
                json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
                + "\n"
            ).encode()
            prepared = hashlib.sha256(body).hexdigest()
            write_json(state_file, {**prior, "prepared_sha256": prepared})
            temp = state_dir / "feed-prepared.json"
            temp.write_bytes(body)
            temp.replace(path)
        if (
            git(root, "diff", "--quiet", "HEAD", "--", ARTIFACT, check=False).returncode
            == 0
        ):
            return "current"
        if git(root, "rev-parse", "HEAD").stdout.strip() != local:
            raise RuntimeError("branch moved before snapshot commit")
        git(root, "commit", "--only", "-m", TITLE, "--", ARTIFACT)
        commit = git(root, "rev-parse", "HEAD").stdout.strip()
        changed = git(
            root, "diff-tree", "--no-commit-id", "--name-only", "-r", commit
        ).stdout.splitlines()
        if git(root, "rev-parse", commit + "^").stdout.strip() != local or changed != [
            ARTIFACT
        ]:
            raise RuntimeError("concurrent commit; leaving publication to branch owner")
        write_json(state_file, dict(parent=local, pending_commit=commit))
        git(root, "push", "origin", commit + ":" + REF)
        write_json(
            state_file,
            dict(published_utc=panel_feed.timestamp(datetime.now(UTC)), commit=commit),
        )
        return "published"


def wait_until(utc_deadline, max_awake_seconds):
    """Notice elapsed UTC time after Mac sleep and bound waits after a backward clock step."""
    awake_deadline = time.monotonic() + max_awake_seconds
    while True:
        remaining = min(utc_deadline - time.time(), awake_deadline - time.monotonic())
        if remaining <= 0:
            return
        time.sleep(min(15, remaining))


def periodic():
    # The HTTP server remains responsive during Git and restarts this thread on launch.
    hourly_job = None
    state_file = DATA / "status/publisher.json"
    waited_publication = None
    while True:
        try:
            state = panel_feed.read_json(state_file, {})
            last = state.get("published_utc")
            if last and last != waited_publication:
                published_at = panel_feed.moment(last).timestamp()
                elapsed = time.time() - published_at
                if 0 <= elapsed < INTERVAL:
                    wait_until(published_at + INTERVAL, INTERVAL - elapsed)
            hourly_job = refresh_closed_hour(hourly_job)
            publish()
            # A full interval below covers this receipt even if UTC moves backwards.
            # A new receipt from a different publisher still gets its own due time.
            waited_publication = panel_feed.read_json(state_file, {}).get("published_utc")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            try:
                state_file.parent.mkdir(parents=True, exist_ok=True)
                write_json(
                    state_file.with_name("publisher-error.json"),
                    dict(at_utc=panel_feed.timestamp(datetime.now(UTC)), reason=reason),
                )
            except OSError:
                print(
                    f"Panel publication failed ({reason}), error receipt unavailable",
                    file=sys.stderr,
                )
            waited_publication = None
            wait_until(time.time() + 60, 60)
            continue
        wait_until(time.time() + INTERVAL, INTERVAL)


def refresh_closed_hour(previous, data=DATA, now=None):
    """Build closed UTC hours once from local sealed samples; the recorder owns the network."""
    from latency.tape_sweep.fetch import exclusion_until

    now = time.time() if now is None else now
    if previous is not None and previous.poll() is None:
        return previous
    if exclusion_until(now, safety=120):
        return None
    folder = data / "rewards/hourly_pool_share"
    if not (folder / "cohort.json").is_file():
        return None
    end_minute = int(now // 3600) * 60
    receipt = panel_feed.read_json(folder / "status.json", {})
    through = receipt.get("as_of_utc")
    if through and panel_feed.moment(through).timestamp() >= end_minute * 60:
        return None
    # The published calculator resumes under a cross-process lock after a Mac restart.
    with (folder / "hourly-worker.log").open("ab") as log:
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "latency.rewards.hourly_pool_share",
                "--stop",
                str(end_minute),
            ],
            cwd=data.parent.parent,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["read", "publish"])
    parser.add_argument("--revision")
    parser.add_argument("--read-at")
    parser.add_argument("--scheduled")
    args = parser.parse_args()
    if args.command == "read":
        if not all((args.revision, args.scheduled)):
            parser.error("read requires --revision and --scheduled")
        when = panel_feed.moment(args.read_at) if args.read_at else datetime.now(UTC)
        panel_feed.note_read(
            DATA, args.revision, when, panel_feed.moment(args.scheduled)
        )
    else:
        print(publish())
