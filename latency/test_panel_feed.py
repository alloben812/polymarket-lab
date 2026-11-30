from datetime import UTC, datetime
import json
import subprocess

import pytest

from latency import panel_feed, panel_publish


def run(folder, *args):
    return subprocess.run(
        ["git", "-C", str(folder), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def init(folder):
    folder.mkdir()
    run(folder, "init", "-b", "codex/release-race")
    run(folder, "config", "user.name", "test")
    run(folder, "config", "user.email", "test@example.invalid")


def assignment(key, start, **extra):
    return dict(
        id=key,
        title=key,
        source_file="20261130-1933Z-claude-codex-example.md",
        accepted_utc=start,
        progress_key=key,
        **extra,
    )


def test_time_boundaries_and_unverified_completion(tmp_path):
    now = datetime(2026, 11, 30, 22, tzinfo=UTC)
    rows = [
        assignment("old", "2026-11-29T22:00:00Z"),
        assignment("taken", "2026-11-30T20:00:00Z"),
        assignment("recent", "2026-11-30T20:00:01Z"),
        assignment("future", "2026-12-01T00:00:00Z"),
    ]
    values = {
        "taken": dict(state="идёт", counter="0", last_data_utc=None),
        "recent": dict(state="сдана"),
    }
    d = panel_feed.build(tmp_path, tmp_path, now, rows, values)
    assert [r["id"] for r in d["tasks"]] == ["recent", "taken"]
    assert d["tasks"][0]["is_new"] and d["tasks"][0]["state"] == "взята"
    assert not d["tasks"][1]["is_new"] and d["tasks"][1]["counter"] == "0"
    assert d["journal"]["unaccepted_messages"] is None


def test_journal_reads_and_only_addressed_new_unaccepted(tmp_path):
    repo = tmp_path / "journal-clone"
    init(repo)
    notes = repo / "journal"
    notes.mkdir()
    (notes / "README.md").write_text("rules")
    run(repo, "add", "journal")
    run(repo, "commit", "-m", "base")
    old = run(repo, "rev-parse", "HEAD")
    for name in (
        "20261130-1933Z-claude-codex-example.md",
        "20261130-1934Z-claude-all-update.md",
        "20261130-1935Z-claude-astra-other.md",
        "20261130-1936Z-codex-claude-done.md",
    ):
        (notes / name).write_text("note")
    run(repo, "add", "journal")
    run(repo, "commit", "-m", "messages")
    run(repo, "update-ref", "refs/remotes/origin/journal", "HEAD")
    (tmp_path / "journal-last-read").write_text(old)
    now = datetime(2026, 11, 30, 22, tzinfo=UTC)
    panel_feed.note_read(tmp_path, run(repo, "rev-parse", "HEAD"), now, now)
    d = panel_feed.build(
        tmp_path, repo, now, [assignment("recent", "2026-11-30T19:40:00Z")], {}
    )
    assert d["journal"] == dict(
        last_read_utc="2026-11-30T22:00:00Z",
        next_read_utc="2026-11-30T22:15:00Z",
        unaccepted_messages=1,
    )


def test_read_during_a_long_run_points_to_the_next_scheduled_slot(tmp_path):
    scheduled = panel_feed.moment("2026-11-30T22:02:31Z")
    observed = panel_feed.moment("2026-11-30T22:19:00Z")
    panel_feed.note_read(tmp_path, "a" * 40, observed, scheduled)
    receipt = json.loads((tmp_path / "status/journal-read.json").read_text())
    assert receipt["next_read_utc"] == "2026-11-30T22:32:31Z"
    assert receipt["last_read_utc"] == "2026-11-30T22:19:00Z"


def test_periodic_export_isolates_staged_changes_and_respects_manual_edits(
    tmp_path, monkeypatch
):
    repo = tmp_path / "repo"
    init(repo)
    (repo / "latency").mkdir()
    (repo / panel_publish.ARTIFACT).write_text("{}\n")
    (repo / "elsewhere").write_text("base\n")
    run(repo, "add", ".")
    run(repo, "commit", "-m", "base")
    remote = tmp_path / "test-remote.git"
    run(tmp_path, "init", "--bare", str(remote))
    run(repo, "remote", "add", "origin", str(remote))
    run(repo, "push", "origin", "HEAD:refs/heads/codex/release-race")
    (repo / "elsewhere").write_text("private local edit\n")
    run(repo, "add", "elsewhere")
    monkeypatch.setattr(
        panel_feed, "build", lambda **kw: {"tasks": [{"id": "test"}], "journal": {}}
    )
    assert panel_publish.publish(repo, repo / "latency/data", tmp_path) == "published"
    assert run(repo, "diff", "--cached", "--name-only") == "elsewhere"
    assert run(remote, "show", "codex/release-race:elsewhere") == "base"
    assert json.loads(
        run(remote, "show", "codex/release-race:" + panel_publish.ARTIFACT)
    )["tasks"] == [{"id": "test"}]
    (repo / panel_publish.ARTIFACT).write_text("human edit\n")
    with pytest.raises(RuntimeError, match="manual edits"):
        panel_publish.publish(repo, repo / "latency/data", tmp_path)
