"""Build the owner's public task feed from verified assignments and local counters."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
import json
import re
import subprocess

from latency.run import DATA, HERE, JOURNAL, write_json

NAME = re.compile(r"^(\d{8}-\d{4}Z)-[\w-]+\.md$", re.ASCII)
INCOMING = re.compile(r"^\d{8}-\d{4}Z-(?:claude|claude-local|astra)-(?:codex|all)-")
SOURCE_URL = "https://github.com/alloben812/polymarket-lab/blob/journal/journal/"
STATE = {"взята", "идёт", "ждёт данных", "сдана"}


def moment(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("UTC offset required")
    return stamp.astimezone(UTC)


def timestamp(when):
    return when.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def note_read(data, revision, when, scheduled):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("journal commit required")
    interval = timedelta(minutes=15)
    next_time = scheduled + max(1, (when - scheduled) // interval + 1) * interval
    dest = data / "status" / "journal-read.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        dest,
        dict(
            read_revision=revision,
            last_read_utc=timestamp(when),
            next_read_utc=timestamp(next_time),
        ),
    )


def pending(journal, processed, accepted):
    if not re.fullmatch(r"[a-f0-9]{40}", processed):
        return None
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                str(journal),
                "diff",
                "--name-only",
                "--diff-filter=A",
                processed,
                "refs/remotes/origin/journal",
                "--",
                "journal/",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    names = {Path(path).name for path in result.stdout.splitlines()}
    return sum(bool(INCOMING.match(name)) and name not in accepted for name in names)


def build(data=DATA, journal=JOURNAL, now=None, assignments=None, observations=None):
    now = now or datetime.now(UTC)
    if assignments is None:
        assignments = read_json(HERE / "panel_assignments.json", [])
    if observations is None:
        from latency.panel_progress import progress

        observations = progress(data)
    try:
        processed = (data / "journal-last-read").read_text().strip()
    except FileNotFoundError:
        processed = ""
    receipt = read_json(data / "status" / "journal-read.json", {})
    read_at = receipt.get("last_read_utc")
    due = receipt.get("next_read_utc")
    tasks, accepted = [], set()
    for entry in assignments:
        started = moment(entry["accepted_utc"])
        age = now - started
        if age < timedelta(0):
            continue
        source_file = entry["source_file"]
        accepted.add(source_file)
        if age >= timedelta(days=1):
            continue
        match = NAME.fullmatch(source_file)
        if not match:
            raise ValueError("invalid journal source filename")
        source_time = datetime.strptime(match[1], "%Y%m%d-%H%MZ").replace(tzinfo=UTC)
        observed = observations.get(entry["progress_key"], {})
        submitted = entry.get("submitted_utc")
        if submitted and moment(submitted) > now:
            submitted = None
        state = observed.get("state", "взята")
        if state not in STATE or state == "сдана" and not submitted:
            state = "взята"
        if submitted:
            state = "сдана"
        last = observed.get("last_data_utc")
        count = observed.get("counter", "Нет измерения")
        if entry["progress_key"] == "receipt" and submitted:
            last = submitted
            count = entry.get("counter") or "1 сообщение о сдаче"
        tasks.append(
            dict(
                id=entry["id"],
                title=entry["title"],
                source_file=source_file,
                source_utc=timestamp(source_time),
                source_url=SOURCE_URL + source_file,
                accepted_utc=timestamp(started),
                accepted_evidence=entry.get("accepted_evidence"),
                accepted_by="не позднее" in (entry.get("accepted_evidence") or "").lower(),
                state=state,
                submitted_utc=timestamp(moment(submitted)) if submitted else None,
                submission_file=entry.get("submission_file") if submitted else None,
                counter=count,
                last_data_utc=last,
                expected=observed.get("expected") or entry.get("expected"),
                expected_utc=entry.get("expected_utc"),
                is_new=age < timedelta(hours=2),
            )
        )
    tasks.sort(key=lambda t: (t["accepted_utc"], t["id"]), reverse=True)
    return dict(
        generated_utc=timestamp(now),
        timezone="Europe/Belgrade",
        journal=dict(
            last_read_utc=read_at,
            next_read_utc=due,
            unaccepted_messages=pending(journal, processed, accepted),
        ),
        tasks=tasks,
    )
