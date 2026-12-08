from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from latency import owner_page


NOW = datetime(2026, 12, 8, 3, 40, tzinfo=UTC)
REVIEWED = {
    "stages": [
        {
            "items": [
                {
                    "n": "9.3",
                    "state": "run",
                    "label": "идёт",
                    "res": "Четыре проверки приняты. 5) Футбол топ-лиг, старый счётчик.",
                },
                {
                    "n": "9.4",
                    "state": "run",
                    "label": "идёт",
                    "res": "Другая проверка.",
                },
            ]
        }
    ]
}


def feed(**changes):
    row = dict(
        id="round1-fade",
        source_file=owner_page.FADE_SOURCE,
        state="ждёт данных",
        submitted_utc=None,
        counter="Обработано часов — 115/1 048",
        last_data_utc="2026-12-03T03:26:48Z",
    )
    return {"generated_utc": NOW.isoformat(), "backlog": [{**row, **changes}]}


def test_wait_then_resume_only_last_study():
    for source, expected in (
        (feed(), "wait"),
        (
            feed(
                state="идёт",
                counter="Обработано часов — 116/1 048",
                last_data_utc=NOW.isoformat(),
            ),
            "run",
        ),
    ):
        plan = deepcopy(REVIEWED)
        owner_page.apply_round1_progress(
            plan, REVIEWED, owner_page.round1_progress(source, NOW)
        )
        item, other = plan["stages"][0]["items"]
        row = source["backlog"][0]
        assert (item["state"], item["label"]) == (expected, row["state"])
        assert item["res"].startswith("Четыре проверки приняты.")
        assert item["res"].endswith(row["counter"])
        assert "старый счётчик" not in item["res"]
        assert other == REVIEWED["stages"][0]["items"][1]


@pytest.mark.parametrize(
    "change",
    [
        {"state": "ok"},
        {"res": "Координатор пересмотрел круг незавершённых проверок."},
    ],
)
def test_changed_coordinator_row_wins(change):
    current = deepcopy(REVIEWED)
    current["stages"][0]["items"][0].update(change)
    before = deepcopy(current)
    owner_page.apply_round1_progress(
        current, REVIEWED, owner_page.round1_progress(feed(), NOW)
    )
    assert current == before


@pytest.mark.parametrize(
    "source, as_of",
    [
        (feed(), NOW + timedelta(minutes=20, seconds=1)),
        (feed(), NOW - timedelta(seconds=1)),
        ({"generated_utc": NOW.isoformat()}, NOW),
        ({**feed(), "tasks": feed()["backlog"]}, NOW),
        (feed(state="взята"), NOW),
        (feed(source_file="another-assignment.md"), NOW),
        (feed(last_data_utc=None), NOW),
        (feed(state="идёт"), NOW),
        (feed(last_data_utc=(NOW + timedelta(seconds=1)).isoformat()), NOW),
        (feed(submitted_utc=NOW.isoformat()), NOW),
    ],
)
def test_unconfirmed_feed_leaves_reviewed_plan_intact(source, as_of):
    progress = owner_page.round1_progress(source, as_of)
    assert progress is None
    plan = deepcopy(REVIEWED)
    owner_page.apply_round1_progress(plan, REVIEWED, progress)
    assert plan == REVIEWED


def test_render_expires_cached_input_without_a_new_git_commit(monkeypatch, tmp_path):
    clock = NOW

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock

    monkeypatch.setattr(owner_page, "datetime", Clock)
    monkeypatch.setattr(owner_page, "git", lambda *args: b"same-plan\nsame-release\n")
    monkeypatch.setattr(owner_page, "published_feed", lambda *args: (None, feed()))
    monkeypatch.setattr(owner_page, "_build", lambda *args: args[-1])
    assert owner_page.render(tmp_path)[0] == "ждёт данных"
    clock += timedelta(minutes=21)
    assert owner_page.render(tmp_path) is None
