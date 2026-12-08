"""Build the owner's full plan locally from published data and a reviewed renderer."""

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock

from latency.panel_feed import moment
from latency.panel_plan import REF as PLAN_REF, REGISTRY_IDS
from latency.panel_publish import INTERVAL

REPO = Path(__file__).resolve().parents[1]
PAGE = Path("research/status_page")
PATCH = Path(__file__).with_name("owner_page_remaining.patch")
RELEASE_REF = "refs/heads/codex/release-race"
RENDERER = "2887a88b748555029a471f8e8a04811bbd745026"
PATCHED_BUILDER_SHA256 = (
    "0f85a2c9bf6c68201fc8d274f4b317fcd21a4acb3045c044bdfec95c8e0eac69"
)
DATA_FILES = (
    "status/status_data.json",
    "status/cloud_rows.json",
    "reward_market_rows.json",
)
LOCK = Lock()
FADE_SOURCE = "20261130-2303Z-claude-codex-round1-fade-test-and-empty-band-question.md"


def git(repo, *args, data=None):
    return subprocess.run(
        ["git", "--no-replace-objects", *args],
        cwd=repo,
        input=data,
        capture_output=True,
        check=True,
        timeout=10,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"},
    ).stdout


def utc_stamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timestamp without timezone")
    return dt.astimezone(UTC).strftime("%d.%m.%Y %H:%M UTC")


def apply_release_receipts(plan, reviewed_plan, assignments):
    # Only supersede a pending row that still matches the reviewed coordinator
    # snapshot. A reopened release or a decision owned by the coordinator wins.
    reviewed = {
        item["n"]: item
        for stage in reviewed_plan["stages"]
        for item in stage["items"]
        if item.get("n") in REGISTRY_IDS and item.get("state") in {"wait", "run"}
    }
    receipts = {
        entry["id"]: entry
        for entry in assignments
        if entry.get("progress_key") == "receipt"
        and entry.get("submitted_utc")
        and entry.get("submission_file")
    }
    for stage in plan["stages"]:
        for item in stage["items"]:
            step = item.get("n")
            receipt = receipts.get(REGISTRY_IDS.get(step))
            if receipt and item == reviewed.get(step):
                item.update(
                    state="ok",
                    label="замер сдан",
                    res=receipt.get("expected") or receipt["counter"],
                )


@lru_cache(maxsize=1)
def published_feed(repo, release):
    raw = git(repo, "cat-file", "blob", f"{release}:latency/codex-status.json")
    return raw, json.loads(raw)


def round1_progress(feed, now):
    rows = [
        row
        for key in ("tasks", "backlog")
        for row in feed.get(key, [])
        if row.get("id") == "round1-fade"
    ]
    if len(rows) != 1:
        return None
    row = rows[0]
    if (
        row.get("source_file") != FADE_SOURCE
        or row.get("submitted_utc")
        or row.get("state") not in {"идёт", "ждёт данных"}
        or not isinstance(row.get("counter"), str)
        or not row["counter"].strip()
    ):
        return None
    try:
        published = moment(feed["generated_utc"])
        last_data = moment(row["last_data_utc"])
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    if not timedelta(0) <= now - published <= timedelta(seconds=2 * INTERVAL):
        return None
    if last_data > published or (
        row["state"] == "идёт" and published - last_data > timedelta(minutes=15)
    ):
        return None
    return row["state"], row["counter"]


def apply_round1_progress(plan, reviewed, progress):
    if not progress:
        return
    original = next(
        (
            item
            for stage in reviewed["stages"]
            for item in stage["items"]
            if item.get("n") == "9.3"
        ),
        None,
    )
    if not original:
        return
    history, marker, _ = original["res"].partition("5) Футбол топ-лиг")
    if original["state"] != "run" or not marker:
        return
    label, counter = progress
    for stage in plan["stages"]:
        for item in stage["items"]:
            if item == original:
                item.update(
                    state="wait" if label == "ждёт данных" else "run",
                    label=label,
                    res=f"{history}{marker}, покупка против первого скачка. {counter}",
                )


@lru_cache(maxsize=1)
def _build(repo, plan, release, patch, progress):
    raw_feed, feed = published_feed(repo, release)
    try:
        feed_stamp = utc_stamp(feed["generated_utc"])
    except (KeyError, ValueError, TypeError):
        feed_stamp = "время неизвестно"
    plan_date = (
        git(repo, "log", "-1", "--format=%cI", plan, "--", str(PAGE / DATA_FILES[0]))
        .decode()
        .strip()
    )
    stamp = f"План Фейбла {utc_stamp(plan_date)} · Лента Mac {feed_stamp}"

    with TemporaryDirectory(prefix="polymarket-owner-plan-") as name:
        temp = Path(name)
        page = temp / PAGE
        work = page / "status"
        work.mkdir(parents=True)
        for f in DATA_FILES:
            (page / f).write_bytes(git(repo, "cat-file", "blob", f"{plan}:{PAGE / f}"))
        plan_file = work / "status_data.json"
        plan_data = json.loads(plan_file.read_bytes())
        reviewed = json.loads(
            git(repo, "cat-file", "blob", f"{RENDERER}:{PAGE}/status/status_data.json")
        )
        assignments = json.loads(
            git(repo, "cat-file", "blob", f"{release}:latency/panel_assignments.json")
        )
        apply_release_receipts(plan_data, reviewed, assignments)
        apply_round1_progress(plan_data, reviewed, progress)
        plan_file.write_text(
            json.dumps(plan_data, ensure_ascii=False), encoding="utf-8"
        )
        (page / "codex-status.json").write_bytes(raw_feed)
        for filename in ("build_status.py", "template.html"):
            (work / filename).write_bytes(
                git(repo, "cat-file", "blob", f"{RENDERER}:{PAGE}/status/{filename}")
            )
        git(
            temp,
            "apply",
            "--include=research/status_page/status/build_status.py",
            "--include=research/status_page/status/template.html",
            "-",
            data=patch,
        )
        builder = work / "build_status.py"
        if sha256(builder.read_bytes()).hexdigest() != PATCHED_BUILDER_SHA256:
            raise ValueError("unreviewed owner-page builder")
        template = work / "template.html"
        html = template.read_text(encoding="utf-8")
        old = '<div class="stamp">Обновлено <b id="stamp"></b></div>'
        if html.count(old) != 1:
            raise ValueError("could not label plan and feed timestamps")
        template.write_text(
            html.replace(old, '<div class="stamp" id="stamp"></div>'), encoding="utf-8"
        )
        subprocess.run(
            [sys.executable, "-I", "-S", str(builder), stamp],
            cwd=work,
            env={"PATH": os.defpath},
            capture_output=True,
            check=True,
            timeout=10,
        )
        return (work / "status.html").read_bytes()


def render(repo=REPO):
    with LOCK:
        # Resolve both immutable inputs together before reading any of their files.
        plan, release = (
            git(repo, "rev-parse", PLAN_REF, RELEASE_REF).decode().splitlines()
        )
        _, feed = published_feed(repo, release)
        # A cached waiting state must expire even when the publisher stops making commits.
        return _build(
            repo,
            plan,
            release,
            PATCH.read_bytes(),
            round1_progress(feed, datetime.now(UTC)),
        )
