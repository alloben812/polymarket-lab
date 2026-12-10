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


def test_hourly_refresh_uses_closed_boundary_and_skips_macro_window(
    tmp_path, monkeypatch
):
    folder = tmp_path / "rewards/hourly_pool_share"
    folder.mkdir(parents=True)
    (folder / "cohort.json").write_text("{}")
    (folder / "status.json").write_text('{"as_of_utc":"2026-11-30T23:30Z"}')
    launches = []

    def spawn(cmd, **kwargs):
        launches.append(cmd)
        return "started"

    monkeypatch.setattr(panel_publish.subprocess, "Popen", spawn)

    def at(stamp):
        return panel_feed.moment(stamp).timestamp()

    assert (
        panel_publish.refresh_closed_hour(None, tmp_path, at("2026-11-30T23:50Z"))
        is None
    )
    assert (
        panel_publish.refresh_closed_hour(None, tmp_path, at("2026-12-01T15:00Z"))
        is None
    )
    assert (
        panel_publish.refresh_closed_hour(None, tmp_path, at("2026-12-01T00:03Z"))
        == "started"
    )
    assert len(launches) == 1
    assert launches[0][-1] == str(int(at("2026-12-01T00:00Z") // 60))


@pytest.mark.parametrize(
    ("phase", "clock_jump", "expected_awake"),
    [
        ("startup", 0, 530),
        ("startup", 3600, 15),
        ("published", 0, 600),
        ("published", 3600, 15),
        ("published", -300, 600),
        ("retry", 0, 60),
        ("retry", 3600, 15),
        ("retry", -300, 60),
    ],
)
def test_periodic_publisher_wakes_on_utc_deadline(
    tmp_path, monkeypatch, phase, clock_jump, expected_awake
):
    from types import SimpleNamespace

    wall = datetime(2026, 12, 10, 11, tzinfo=UTC).timestamp()
    awake = 0
    sleeps = []
    attempts = []
    state = {}
    if phase == "startup":
        state["published_utc"] = datetime.fromtimestamp(wall - 70, UTC).isoformat()

    def sleep(seconds):
        nonlocal awake, wall
        assert 0 < seconds <= 15
        wall += seconds + (clock_jump if not sleeps else 0)
        awake += seconds
        sleeps.append(seconds)

    def publish():
        attempts.append(awake)
        if phase == "startup" or len(attempts) == (2 if phase == "retry" else 3):
            raise StopIteration
        if phase == "retry":
            raise OSError("temporary failure")
        state["published_utc"] = datetime.fromtimestamp(wall, UTC).isoformat()

    clock = SimpleNamespace(time=lambda: wall, monotonic=lambda: awake, sleep=sleep)
    monkeypatch.setattr(panel_publish, "time", clock)
    monkeypatch.setattr(panel_publish, "DATA", tmp_path)
    monkeypatch.setattr(panel_feed, "read_json", lambda path, default: state.copy())
    monkeypatch.setattr(panel_publish, "refresh_closed_hour", lambda previous: None)
    monkeypatch.setattr(panel_publish, "publish", publish)
    with pytest.raises(StopIteration):
        panel_publish.periodic()
    expected_attempts = [expected_awake] if phase == "startup" else [0, expected_awake]
    if phase == "published":
        expected_attempts.append(expected_awake + panel_publish.INTERVAL)
    assert attempts == expected_attempts
    assert (tmp_path / "status/publisher-error.json").exists() == (phase == "retry")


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

    def candidates(root):
        assert root == repo / "latency/data/rewards"
        return {"basket": [], "top20": [], "as_of_utc": None}

    monkeypatch.setattr("latency.rewards.panel_candidates.build_candidates", candidates)
    assert panel_publish.publish(repo, repo / "latency/data", tmp_path) == "published"
    assert run(repo, "diff", "--cached", "--name-only") == "elsewhere"
    assert run(remote, "show", "codex/release-race:elsewhere") == "base"
    exported = json.loads(
        run(remote, "show", "codex/release-race:" + panel_publish.ARTIFACT)
    )
    assert exported["tasks"] == [{"id": "test"}]
    assert exported["reward_candidates"] == candidates(repo / "latency/data/rewards")
    (repo / panel_publish.ARTIFACT).write_text("human edit\n")
    with pytest.raises(RuntimeError, match="manual edits"):
        panel_publish.publish(repo, repo / "latency/data", tmp_path)


def test_backlog_keeps_old_open_work_once_with_real_states(tmp_path):
    now = panel_feed.moment("2026-11-30T22:00:00Z")
    rows = [
        assignment("running", "2026-11-29T22:00:00Z"),
        assignment("waiting", "2026-11-28T22:00:00Z"),
        assignment(
            "done", "2026-11-28T20:00:00Z", submitted_utc="2026-11-28T22:00:00Z"
        ),
        assignment("latest", "2026-11-29T22:00:01Z"),
        assignment("closed_today", "2026-11-25T12:00:00Z", submitted_utc="2026-11-29T22:00:01Z"),
        assignment("closed_yesterday", "2026-11-25T12:00:00Z", submitted_utc="2026-11-29T22:00:00Z"),
        assignment(
            "later_done", "2026-11-28T21:00:00Z", submitted_utc="2026-12-01T00:00:00Z"
        ),
    ]
    observed = {
        "running": {"state": "идёт", "counter": "3 из 10"},
        "waiting": {"state": "ждёт данных"},
    }
    result = panel_feed.build(tmp_path, tmp_path, now, rows, observed)
    assert [row["id"] for row in result["tasks"]] == ["latest", "closed_today"]
    assert result["tasks"][1]["state"] == "сдана"
    older = {row["id"]: row for row in result["backlog"]}
    assert {key: row["state"] for key, row in older.items()} == {
        "running": "идёт",
        "waiting": "ждёт данных",
        "later_done": "взята",
    }
    assert older["running"]["counter"] == "3 из 10"
    assert older["running"]["accepted_utc"] == "2026-11-29T22:00:00Z"


def test_queue_uses_published_content_and_survives_read_until_acceptance(
    tmp_path, monkeypatch
):
    repo = tmp_path / "journal-clone"
    init(repo)
    notes = repo / "journal"
    notes.mkdir()
    initial = "20261130-1900Z-claude-codex-reviewed.md"
    action = "20261130-1930Z-claude-codex-record.md"
    message = "от: Claude · кому: Codex · нужно: выполнить (Снять новые стаканы)\n\nОтвет на прошлую сводку."
    (notes / initial).write_text(message)
    run(repo, "add", "journal")
    run(repo, "commit", "-m", "reviewed old requests")
    base = run(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(panel_feed, "QUEUE_BASE", base)
    new = {
        action: message,
        "20261130-1931Z-claude-all-news.md": "от: Claude · кому: все · нужно: к сведению\n\n**Результаты готовы**",
        "20261130-1932Z-claude-codex-ack.md": "от: Claude · кому: Codex · нужно: ответ\n\nПодтверди получение",
        "20261130-1933Z-claude-codex-misaddressed.md": message.replace(
            "кому: Codex", "кому: Claude-local"
        ),
        "20261130-1934Z-claude-astra-external.md": message,
        "20261130-1935Z-codex-claude-out.md": message,
        "20261130-1936Z-claude-all-astra.md": (
            "от: Claude · кому: все · нужно: выполнить\n\n**Задание для Astra:** записать потоки."
        ),
    }
    for name, text in new.items():
        (notes / name).write_text(text)
    run(repo, "add", "journal")
    run(repo, "commit", "-m", "new messages")
    current = run(repo, "rev-parse", "HEAD")
    run(repo, "update-ref", "refs/remotes/origin/journal", current)
    (notes / action).write_text("unpublished change")
    (tmp_path / "journal-last-read").write_text(base)
    now = panel_feed.moment("2026-11-30T22:00:00Z")

    def read(rows):
        return panel_feed.build(tmp_path, repo, now, rows, {})

    d = read([])
    assert d["journal"]["unaccepted_messages"] == 5
    (queued,) = d["backlog"]
    assert queued["source_file"] == action and queued["source_url"].endswith(
        "/" + action
    )
    assert (
        queued["title"] == "Снять новые стаканы"
        and queued["source_utc"] == "2026-11-30T19:30:00Z"
    )
    assert (
        queued["state"] == "в очереди"
        and queued["accepted_utc"] is None
        and queued["accepted_evidence"] is None
    )
    (tmp_path / "journal-last-read").write_text(current)
    assert (
        read([])["backlog"] == [queued]
        and read([])["journal"]["unaccepted_messages"] == 0
    )
    taken = assignment("active", "2026-11-30T20:00:00Z")
    taken["source_file"] = action
    d = read([taken])
    assert d["backlog"] == [] and [row["id"] for row in d["tasks"]] == ["active"]
    assert set(d["tasks"][0]) == set(queued)


@pytest.mark.parametrize(
    ("need", "body", "expected"),
    [
        ("к сведению и к C-12", "**Правила опубликованы:** выпуск готов.", None),
        (
            "к сведению и к C-12",
            "**Что нужно от C-12 в первом отчёте**: указать снимки.",
            "Что нужно от C-12 в первом отчёте",
        ),
        ("выполнить (подтвердить получение)", "Служебная проверка", None),
        ("выполнить (Claude-local — п. 2)", "Расписание для другого исполнителя", None),
        ("выполнить", "## Сверить источники", "Сверить источники"),
    ],
)
def test_action_headings_follow_journal_convention(need, body, expected):
    assert (
        panel_feed.action_title(
            f"от: Claude · кому: Codex, Claude-local · нужно: {need}\n{body}"
        )
        == expected
    )


@pytest.mark.parametrize(
    ("recipient", "need", "body", "ours"),
    [
        ("Astra", "выполнить", "Снять новые стаканы", False),
        ("все", "выполнить (только Astra)", "Записать источники", False),
        ("Codex, Astra", "выполнить", "**Astra:** проверь число окон.", False),
        ("все", "выполнить", "Astra: сверить число.\nCodex: сверить время.", True),
        (
            "Codex, Claude-local",
            "выполнить (Codex — п. 4)",
            "Claude-local: снять источники.",
            True,
        ),
        ("все", "выполнить", "", False),
    ],
)
def test_broadcast_only_enters_queue_for_codex(recipient, need, body, ours):
    assert (
        bool(
            panel_feed.action_title(
                f"от: Claude · кому: {recipient} · нужно: {need}\n{body}"
            )
        )
        == ours
    )


def test_joint_assignment_shows_our_clause():
    note = "от: Claude · кому: все · нужно: выполнить\nAstra: сверить число.\nCodex: сверить время."
    assert panel_feed.action_title(note) == "Codex: сверить время."


def test_take_request_distinguishes_assignment_from_prefatory_findings():
    message = """от: Claude · кому: Codex · нужно: взять одну проверку и ответить на один вопрос

1. Итог прошлой проверки.
2. Прошу взять своим кодом проверку RND1-02. Правила заморожены.
"""
    assert panel_feed.action_title(message) == "взять своим кодом проверку RND1-02"


def hourly_csv(minutes_after_start):
    from latency.rewards.hourly_pool_share import (
        MODES,
        START,
        csv_data,
        empty_bins,
        render,
    )

    stop = START + minutes_after_start
    hours = {
        hour: {
            **{m: empty_bins() for m in MODES},
            "recorded": 0,
            "listed": 0,
            "all_books": 0,
        }
        for hour in range(START - START % 60, stop, 60)
    }
    return csv_data(render(hours, 1, START, stop))


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (5, "2026-11-30T20:50Z"),
        (15, "2026-11-30T21:00Z"),
        (18, "2026-11-30T21:03Z"),
        (75, "2026-11-30T22:00Z"),
    ],
)
def test_hourly_series_reports_csv_end_while_worker_is_ahead(
    tmp_path, elapsed, expected
):
    folder = tmp_path / "rewards/hourly_pool_share"
    folder.mkdir(parents=True)
    # The file can be behind the worker. Gaps reduce recorded_minutes, not the window length.
    (folder / "status.json").write_text(
        json.dumps(
            dict(stage="reading_local_files", requested_stop_utc="2026-12-01T14:00Z")
        )
    )
    (folder / "hourly.csv").write_text(hourly_csv(elapsed))
    series = panel_publish.public_hourly_series(tmp_path)
    assert series["as_of_utc"] == expected
    assert all(r["recorded_minutes"] == 0 for r in series["rows"])


def test_hourly_series_keeps_one_csv_generation_on_replacement(tmp_path, monkeypatch):
    folder = tmp_path / "rewards/hourly_pool_share"
    folder.mkdir(parents=True)
    path = folder / "hourly.csv"
    path.write_text(hourly_csv(15))
    new = folder / "next.csv"
    new.write_text(hourly_csv(75))
    (folder / "status.json").write_text(
        '{"stage":"ready","as_of_utc":"2026-12-01T01:00Z"}'
    )
    read = panel_publish.csv.DictReader

    def replace_then_read(open_file):
        new.replace(path)
        return read(open_file)

    with monkeypatch.context() as patch:
        patch.setattr(panel_publish.csv, "DictReader", replace_then_read)
        previous = panel_publish.public_hourly_series(tmp_path)
    assert (len(previous["rows"]), previous["as_of_utc"]) == (2, "2026-11-30T21:00Z")
    latest = panel_publish.public_hourly_series(tmp_path)
    assert (len(latest["rows"]), latest["as_of_utc"]) == (4, "2026-11-30T22:00Z")


@pytest.mark.parametrize("contents", ["", "hour_utc,mode,window_state\n"])
def test_empty_hourly_csv_has_no_cutoff(tmp_path, contents):
    folder = tmp_path / "rewards/hourly_pool_share"
    folder.mkdir(parents=True)
    (folder / "status.json").write_text(
        '{"stage":"ready","as_of_utc":"2026-12-01T14:00Z"}'
    )
    assert panel_publish.public_hourly_series(tmp_path) is None
    (folder / "hourly.csv").write_text(contents)
    series = panel_publish.public_hourly_series(tmp_path)
    assert series["rows"] == [] and series["as_of_utc"] is None
