from subprocess import run

import pytest

from latency import panel_plan as panel


def git(repo, *args):
    return run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def source(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Plan fixture")
    return tmp_path


def publish(
    repo,
    state="ждёт 8.1",
    owner="координатор; Codex",
    *,
    extra="",
    title=panel.SOURCE_TITLE,
):
    (repo / "HANDOFF.md").write_text(
        "# Общий план\n\n| # | Этап | Кто | Статус |\n"
        f"| 8.2 | {title} | {owner} | {state} |\n" + extra
    )
    git(repo, "add", "HANDOFF.md")
    git(repo, "commit", "-qm", "plan")
    rev = git(repo, "rev-parse", "HEAD")
    git(repo, "update-ref", panel.REF, rev)
    return rev


def test_queue_is_from_published_plan_and_links_to_exact_row(source):
    rev = publish(source)
    (result,) = panel.pending_steps(
        source,
        [dict(id="signed-source", title="4.4. Запись реакций из сообщения 2215Z")],
    )
    assert result["source_url"].endswith(rev + "/HANDOFF.md#L4")
    assert (
        result["state"] == "по плану"
        and "8.1" in result["expected"]
        and "Codex" in result["owner"]
    )
    assert "accepted_utc" not in result and "submitted_utc" not in result
    (source / "HANDOFF.md").write_text("local uncommitted file")
    assert panel.pending_steps(source, [])[0] == result


@pytest.mark.parametrize(
    "state",
    [
        "идёт",
        "сдано",
        "снято",
        "ждёт 8.1, часть уже выполняется",
        "выполнено",
        "передано Codex",
    ],
)
def test_drop_if_status_changes(source, state):
    publish(source)
    assert panel.pending_steps(source, [])
    publish(source, state)
    assert panel.pending_steps(source, []) == []


@pytest.mark.parametrize(
    "entry",
    [
        {"id": "plan-8-2"},
        {"id": "future-source", "plan_step": "8.2"},
        {"plan_steps": ["8.2", "8.3"]},
        {
            "title": "Пункт 8.2 — расширение источников",
            "submitted_utc": "2026-11-30T23:59:00Z",
        },
        {"title": panel.SOURCE_TITLE},
    ],
)
def test_accepted_or_submitted_takes_precedence(source, entry):
    publish(source)
    assert panel.pending_steps(source, [entry]) == []


def test_ref_owner_and_identity_must_be_verified(source):
    assert panel.pending_steps(source, []) == []
    publish(source, owner="владелец; Claude-local")
    assert panel.pending_steps(source, []) == []
    publish(source, title="Проверка правила для учебной заявки")
    assert (
        panel.pending_steps(source, [])[0]["title"]
        == "Проверка правила для учебной заявки"
    )
    publish(source, extra=f"| 8.2 | {panel.SOURCE_TITLE} | Codex | в очереди |\n")
    assert panel.pending_steps(source, []) == []


def test_distinct_substep_is_not_an_assignment_of_the_parent(source):
    publish(source)
    assert panel.pending_steps(source, [{"title": "8.2.1 Первичная подготовка данных"}])


def test_new_step_and_shared_release_assignments(source):
    rev = publish(
        source,
        extra=(
            "| 4.2 | Замер вакансий | Claude-local, Codex | ждёт 1 декабря |\n"
            "| 4.3 | Замер занятости | Claude-local, Codex | ждёт 4 декабря |\n"
            "| 9.1 | Следующее наблюдение | Codex (C-18, часть Б); координатор | ожидает выхода календаря |\n"
            "| 9.2 | Новый расчёт | Codex | в очереди |\n"
            "| 9.3 | Запись | Analyst-Codex | в очереди |\n"
            "| 9.4 | Управление | владелец; Codex | запланировано |\n"
            "| 9.5 | Странный статус | Codex | уточняется |\n"
            "| 9.6 | Новая проверка | Codex | запланирована; часть уже выполняется |\n"
            "\n| 9.7 | В другой таблице | Codex | в очереди |\n"
        ),
    )
    assignments = [
        {"id": "macro-jolts"},
        {"id": "macro-jobs"},
        {"title": "Этап 9.2. Из журнала"},
    ]
    pending = panel.pending_steps(source, assignments)
    assert [r["plan_step"] for r in pending] == ["8.2", "9.1", "9.4"]
    assert pending[1]["title"] == "Следующее наблюдение"
    assert pending[1]["owner"] == "Codex (C-18, часть Б); координатор"
    assert pending[1]["source_url"].endswith(rev + "/HANDOFF.md#L7")
    assert pending[1]["expected"] == "ожидает выхода календаря"


@pytest.mark.parametrize(
    "status", ["не начата", "в очереди после выпуска", "запланирован на декабрь"]
)
def test_general_prestart_status_comes_from_source(source, status):
    publish(source, state="идёт", extra=f"| 9.7 | Проверка | Codex | {status} |\n")
    (pending,) = panel.pending_steps(source, [])
    assert pending["expected"] == status
    assert panel.pending_steps(source, [{"plan_step": "9.7"}]) == []
    assert panel.pending_steps(source, [{"title": "Проверка"}]) == []


def test_duplicate_conflicting_versions_of_new_step_are_excluded(source):
    publish(
        source,
        extra=(
            "| 9.1 | Новый пункт | Codex | ждёт данных |\n"
            "| 9.1 | Новый пункт | Codex | выполнен |\n"
            "| 6.2 | Бумажная проверка исполнения реальной заявки | Codex | в очереди |\n"
        ),
    )
    assert [r["plan_step"] for r in panel.pending_steps(source, [])] == ["8.2", "6.2"]
