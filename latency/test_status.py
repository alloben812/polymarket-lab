from copy import deepcopy
import json
import os

import pytest

from latency import status


@pytest.fixture
def source_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "DATA", tmp_path)
    monkeypatch.setattr(status, "HERE", tmp_path)
    monkeypatch.setattr(status, "JOURNAL_FILES", tmp_path)
    monkeypatch.setattr(status, "jobs", lambda: {"c5-sources": 42})
    monkeypatch.setattr(status.time, "time", lambda: 1800)
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "worker-status.json").write_text('{"state":"recording"}')
    return sources


def source_row():
    return next(
        row
        for row in status.snapshot()["items"]
        if row["name"] == "Источники и стаканы"
    )


def test_disk_guard_uses_recorded_slots_even_with_a_running_process(source_dir, monkeypatch):
    import json
    import sqlite3
    from latency.disk_policy import RECORDER_STOP

    root = source_dir.parent
    folder = root / "rewards/quoter"
    folder.mkdir(parents=True)
    monkeypatch.setattr(status, "jobs", lambda: {"rewards-quoter-capture": 77})
    receipt = folder / "capture-status.json"
    def capture_row(reason):
        receipt.write_text(json.dumps(dict(state="recording", last=dict(reason=reason), updated_utc_s=1800)))
        return next(row for row in status.snapshot()["items"] if row["proc"] == "PID 77")

    assert status.shared_disk_sample() is None
    with sqlite3.connect(root / "disk-observations.sqlite") as db:
        db.execute("CREATE TABLE observations(ns INTEGER PRIMARY KEY, allocated INTEGER)")
        db.executemany("INSERT INTO observations VALUES(?,?)", [(1_000_000, RECORDER_STOP-1), (2_000_000, RECORDER_STOP)])
    sample = status.shared_disk_sample()
    assert sample["allocated_bytes"] == sample["guard_bytes"] and sample["observed_ms"] == 2
    blocked = capture_row("disk_guard")
    assert (blocked["work_state"], blocked["state"]) == ("remaining", "пауза по диску")
    assert capture_row(None)["work_state"] == "active"
    (folder / "sample-status.json").write_text('{"status":"empty_roster","attempted":false}')
    sample_row = next(row for row in status.snapshot()["items"] if "30-й секунде" in row["name"])
    assert (sample_row["work_state"], sample_row["state"]) == ("remaining", "ждёт рынков для проверки")


def test_interval_rotation(source_dir):
    assert source_row()["state"] == "пока нет данных"
    previous = source_dir / "1180000"
    previous.mkdir()
    old_book = previous / "book.jsonl.gz"
    old_book.touch()
    os.utime(old_book, (1780, 1780))
    (previous / "done.json").write_text('{"end":1781000,"errors":[]}')

    def assert_waiting():
        row = source_row()
        assert row["state"] == "ждёт следующей записи стакана"
        assert row["work_state"] == "active"
        assert row["tone"] == "idle"
        assert row["last"] == status.local(1781)
        assert "конец последнего завершённого интервала" in row["detail"]

    assert_waiting()
    old_book.unlink()  # The daily reducer removes the closed gzip.
    assert_waiting()
    current = source_dir / "1790000"
    current.mkdir()
    assert_waiting()
    book = current / "book.jsonl.gz"
    book.touch()
    os.utime(book, (1795, 1795))
    row = source_row()
    assert row["state"] == "работает"
    assert row["last"] == status.local(1795)


def test_source_window_close_and_separate_publication(source_dir, monkeypatch):
    (source_dir / "worker-status.json").write_text('{"state":"disk_guard"}')
    jobs = {"c5-sources.daily": 7}
    monkeypatch.setattr(status, "jobs", lambda: jobs)
    monkeypatch.setattr(status.time, "time", lambda: status.SOURCE_END - 1)
    assert source_row()["work_state"] == "remaining"
    monkeypatch.setattr(status.time, "time", lambda: status.SOURCE_END)
    def report_row():
        return next(
            row for row in status.snapshot()["items"]
            if row["name"] == "Обработка записи и суточная сводка"
        )

    assert source_row()["work_state"] == "done"
    assert report_row()["work_state"] == "remaining"
    (source_dir / "2026-12-05.published").touch()
    assert "ждёт" in report_row()["state"]
    (source_dir / "2026-12-06.published").touch()
    row = report_row()
    assert row["work_state"] == "done" and "опубликована" in row["state"]


def test_long_rotation_is_stale_and_preserves_worker_error(source_dir):
    folder = source_dir / "1100000"
    folder.mkdir()
    (folder / "done.json").write_text('{"end":1700000,"errors":[]}')
    row = source_row()
    assert row["state"] == "данные устарели"
    assert row["last"] == status.local(1700)

    (source_dir / "worker-status.json").write_text('{"state":"error"}')
    assert source_row()["state"] == "ошибка источника"


def test_sealed_assessment_survives_older_recorder_phase_and_new_collection(
    tmp_path, monkeypatch
):
    import json

    monkeypatch.setattr(status, "DATA", tmp_path)
    monkeypatch.setattr(status, "jobs", lambda: {"c4-legacy": None})
    legacy = tmp_path / "c4-legacy"
    assessments = legacy / "assessments"
    assessments.mkdir(parents=True)
    info = legacy / "status.json"
    info.write_text(json.dumps(dict(phase="reported", runtime="r1", run="first")))
    assessment = dict(
        runtime="r1",
        runs=["first"],
        phase="collecting_more",
        b6_accepted=False,
        resolved_windows=12,
        reason="no_observed_live_intent",
    )
    (assessments / "r1.json").write_text(json.dumps(assessment))

    def row():
        return next(r for r in status.snapshot()["items"] if r["plan"] == "5.2")

    assert row()["state"] == "ждёт следующего запуска"
    assert row()["work_state"] == "remaining"
    assert (
        "полных окон по отчёту 12" in row()["detail"] and "намерение" in row()["detail"]
    )
    monkeypatch.setattr(status, "jobs", lambda: {})
    assert row()["state"] == "остановлена"
    (assessments / "r1.json").write_text(
        json.dumps(dict(assessment, phase="reported", b6_accepted=True))
    )
    assert row()["state"] == "проверка завершена"
    assert row()["work_state"] == "done"
    info.write_text(json.dumps(dict(phase="reported", runtime="r1", run="second")))
    assert row()["state"] == "ожидает проверки критериев"


def test_retired_nhl_jobs_are_visible_without_counting_them_as_expected(
    source_dir, monkeypatch
):
    root = source_dir.parent
    hours = root / "book_gate" / "hours"
    hours.mkdir(parents=True)
    (hours / "closed.json").write_text('{"state":"closed_after_first_hour"}')
    (hours / "status.json").write_text('{"state":"running"}')
    hockey = root / "nhl"
    hockey.mkdir()
    (hockey / "status.json").write_text('{"state":"protocol_failed","active":0}')
    for processes, expected in (
        ({}, "ok"),
        ({"c6-nhl-archive": 7, "nhl-forward": 8}, "warn"),
    ):
        monkeypatch.setattr(status, "jobs", lambda: processes)
        view = status.snapshot()
        rows = {row["plan"]: row for row in view["items"]}
        assert rows["3.5"]["tone"] == rows["5.5"]["tone"] == expected
        assert rows["3.5"]["work_state"] == ("remaining" if processes else "done")
        assert rows["5.5"]["work_state"] == ("remaining" if processes else "withdrawn")
        assert view["total"] == len(status.NAMES) - 1


@pytest.mark.parametrize(
    ("state", "reason", "work_state", "label", "expected_job"),
    [
        ("window_complete", None, "done", "окно наблюдения завершено", 0),
        ("window_complete_missing_monthly", None, "remaining", "окно завершено с пропусками", 0),
        ("observing", None, "active", "работает", 1),
        ("paused", "protected_macro_window", "remaining", "приём отчётов приостановлен", 1),
        ("paused", "research_disk_quota", "remaining", "пауза по диску", 1),
    ],
)
def test_iem_window_status(source_dir, monkeypatch, state, reason, work_state, label, expected_job):
    monkeypatch.setattr(status, "jobs", lambda: {"dated-records-iem": 71} if expected_job else {})
    previous = status.snapshot()
    path = source_dir.parent / "dated-records" / "iem" / "status.json"
    path.parent.mkdir(parents=True)
    missing = ["CLMSEA", "CLMSEW"] if state == "window_complete_missing_monthly" else []
    path.write_text(json.dumps(dict(state=state, reason=reason, missing_monthly=missing)))
    os.utime(path, (1800, 1800))
    view = status.snapshot()
    row = next(r for r in view["items"] if r["plan"] == "RND2-04")
    assert (row["work_state"], row["state"]) == (work_state, label)
    assert view["total"] == previous["total"] + expected_job
    assert view["running"] == previous["running"] + expected_job
    if missing:
        assert "CLMSEA, CLMSEW" in row["detail"]


def test_macro_waiting_then_recording_in_scheduled_window(source_dir, monkeypatch):
    base = source_dir.parent
    (base / "calendar.json").write_text(
        '{"events":[{"id":"jolts","sides":["market"],"at":"1970-01-01T01:00:00Z"}]}'
    )
    monkeypatch.setattr(status, "jobs", lambda: {"release-market": 12})

    def macro_state():
        return next(
            r["work_state"]
            for r in status.snapshot()["items"]
            if r["plan"] == "4.2 / 4.3"
        )

    assert macro_state() == "remaining"
    monkeypatch.setattr(status.time, "time", lambda: 3600)
    assert macro_state() == "active"
    monkeypatch.setattr(status.time, "time", lambda: 3900)
    assert macro_state() == "withdrawn"


def test_rewards_day_report_moves_from_processing_to_done(source_dir, monkeypatch):
    folder = source_dir.parent / "rewards"
    folder.mkdir()
    worker = folder / "status.json"
    worker.write_text('{"state":"capture_finished_waiting_for_report"}')

    def row():
        return next(r for r in status.snapshot()["items"] if r["plan"] == "C-12")

    monkeypatch.setattr(status, "jobs", lambda: {"rewards": 77})
    assert (row()["work_state"], row()["state"]) == ("active", "подводит итоги суток")
    monkeypatch.setattr(status, "jobs", lambda: {})
    assert row()["work_state"] == "remaining"
    worker.write_text('{"state":"completed"}')
    assert row()["work_state"] == "done"


@pytest.mark.parametrize("pid,expected", [(44, "active"), (None, "remaining")])
def test_btc_replay_is_in_progress_while_supervisor_runs(source_dir, monkeypatch, pid, expected):
    legacy = source_dir.parent / "c4-legacy"
    legacy.mkdir()
    (legacy / "status.json").write_text('{"phase":"replay","runtime":"abc"}')
    monkeypatch.setattr(status, "jobs", lambda: {"c4-legacy": pid})
    row = next(r for r in status.snapshot()["items"] if r["plan"] == "5.2")
    assert row["work_state"] == expected


def test_durable_131_clock_assessment_overrides_running_old_supervisor(
    source_dir, monkeypatch
):
    import json

    root = source_dir.parent / "c4-legacy"
    (root / "assessments").mkdir(parents=True)
    (root / "assessments-131").mkdir()

    def write(where, value):
        where.write_text(json.dumps(value))

    write(root / "status.json", {"phase": "recording", "runtime": "abc"})
    write(root / "assessments" / "abc.json", {"runtime": "abc", "resolved_windows": 0})
    write(
        root / "assessments-131" / "abc.json",
        {
            "runtime": "abc",
            "resolved_windows": 8,
            "windows_without_binance_calibration": 10,
            "reason": "fewer_than_12_resolved_windows",
        },
    )
    monkeypatch.setattr(status, "jobs", lambda: {"c4-legacy": 44})
    item = next(r for r in status.snapshot()["items"] if r["plan"] == "5.2")
    assert (
        "полных окон по отчёту 8" in item["detail"]
        and "Binance — 10 окон" in item["detail"]
    )


def test_btc_closed_archive_review_matches_only_the_audited_run(source_dir, monkeypatch):
    import hashlib
    import json

    root = source_dir.parent
    legacy = root / "c4-legacy"
    report = legacy / "runs/runtime/third/b6-evidence.json"
    report.parent.mkdir(parents=True)
    report.write_bytes(b'{"matches":true}')
    audit = root / "forward_paper/third-candle-audit.json"
    audit.parent.mkdir()
    audit.write_text(json.dumps({
        "runtime": "runtime",
        "run": "third",
        "b6_sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
    }))
    (legacy / "coordinator-acceptance.json").write_text('{"accepted":true,"qualified_windows":22}')
    state = dict(
        runtime="runtime",
        run="third",
        phase="needs_review",
        reason="recording_or_replay_failed_validation",
    )
    (legacy / "status.json").write_text(json.dumps(state))
    monkeypatch.setattr(status, "jobs", lambda: {"c4-legacy": None})

    def row():
        return next(r for r in status.snapshot()["items"] if r["plan"] == "5.2")

    assert row()["work_state"] == "done"
    assert "замечаниями" in row()["state"]
    report.write_bytes(b'{"matches":false}')
    assert row()["work_state"] == "remaining"
    (legacy / "status.json").write_text(json.dumps({**state, "run": "fourth"}))
    assert row()["work_state"] == "remaining"


def test_archive_comparison_leaves_remaining_when_processing(source_dir, monkeypatch):
    import json

    folder = source_dir.parent / "archive_compare"
    folder.mkdir()
    (folder / "availability.json").write_text(json.dumps(
        dict(required_hours=["15", "16"], published_hours=["15", "16"], missing_hours=[])))
    worker = folder / "compare-status.json"
    worker.write_text(json.dumps(dict(stage="reading_archive", hour="16", requests=21)))
    os.utime(worker, (1800, 1800))
    (folder / "2026-11-30T15.json").write_text("{}")
    monkeypatch.setattr(status, "jobs", lambda: {"c11-november": 5})
    def current():
        return next(r for r in status.snapshot()["items"] if r["name"] == "Сверка архива с записью Mac")
    assert current()["work_state"] == "active"
    monkeypatch.setattr(status, "jobs", lambda: {})
    assert current()["work_state"] == "remaining"
    (folder / "2026-11-30T16.json").write_text("{}")
    assert current()["work_state"] == "done"


@pytest.mark.skipif(not os.getenv("PMLAB_TEST_PLAYWRIGHT"), reason="requires Playwright and Chromium")
def test_remaining_counts_waiting_tasks_and_services():
    import subprocess

    script = """
        const {chromium} = require(process.env.PMLAB_TEST_PLAYWRIGHT);
        const assert = require('node:assert/strict');
        const data = {
            checked: '04:00', running: 1, total: 11,
            shared_disk: {allocated_bytes:49e9,guard_bytes:48.5e9,quota_bytes:50e9,observed_ms:0},
            coordinator: {tasks: [{state:'идёт'}], backlog: [{state:'в очереди'}],
                plan_backlog: [{state:'по плану'}]},
            items: [...Array.from({length:9}, (_,i) => ({name:'Служба '+i, work_state:'remaining'})),
                {work_state:'active'}, {work_state:'done'}]
        };
        async function assertOnScreen(page, selector) {
            const visible = await page.locator(selector).first().evaluate(el => {
                const box = el.getBoundingClientRect();
                const hit = document.elementFromPoint(box.left + 2, box.top + 4);
                return el.contains(hit) && box.bottom <= innerHeight;
            });
            assert.ok(visible, selector + ' outside the visible results');
        }
        (async () => {
            const browser = await chromium.launch({executablePath:process.env.PMLAB_TEST_CHROMIUM});
            try {
                const page = await browser.newPage({viewport:{width:320,height:568}});
                await page.route('http://localhost/status.json', route => route.fulfill({json:data}));
                await page.route(url => url.pathname === '/', route => route.fulfill({
                    path:process.argv[1], contentType:'text/html'
                }));
                await page.goto('http://localhost/');
                await page.waitForSelector('.service-row');
                assert.equal(await page.locator('#filter-hint').isVisible(), false);
                const plan = page.getByRole('link', {name:'Что осталось по общему плану'});
                for (const view of ['all','active','done','remaining','all']) {
                    await page.locator('label:has(#filter-' + view + ')').click();
                    await assertOnScreen(page, '.plan-queue-link');
                    assert.equal(await plan.getAttribute('href'), '/owner-plan#remaining');
                }
                await page.locator('#shared-disk-alert a').click();
                await page.waitForURL('**/?view=remaining');
                assert.equal(await page.locator('#filter-remaining').isChecked(), true);
                assert.equal(await page.locator('.task-row').count(), 2);
                await page.goto('http://localhost/#remaining');
                await page.waitForSelector('.service-row');
                assert.equal(await page.locator('#filter-remaining').isChecked(), true);
                await page.locator('label:has(#filter-all)').click();
                await page.evaluate(() => scrollTo(0, document.documentElement.scrollHeight));
                await page.locator('label:has(#filter-remaining)').click();
                await assertOnScreen(page, '.task-title h3');
                assert.equal(await page.locator('#remaining-count').textContent(), ' · 11');
                assert.equal(await page.locator('.task-row').count(), 2);
                assert.equal(await page.locator('.service-row').count(), 9);
                for (const [label, target] of [['Поручения · 2','#coord-title'],['Процессы · 9','#services']]) {
                    await page.getByRole('link', {name:label,exact:true}).click();
                    assert.equal(new URL(page.url()).hash, target);
                    assert.equal(new URL(page.url()).searchParams.get('view'), 'remaining');
                }
                await page.reload();
                await page.waitForSelector('.service-row');
                await assertOnScreen(page, '.service-row .name');
                await page.locator('label:has(#filter-remaining)').click();
                await assertOnScreen(page, '.task-title h3');
                assert.equal(new URL(page.url()).hash, '');
                await page.reload();
                await page.waitForSelector('.task-row');
                await assertOnScreen(page, '.task-title h3');
            } finally { await browser.close(); }
        })().catch(error => { console.error(error); process.exitCode = 1; });
    """
    subprocess.run(["node", "-e", script, status.HERE / "status.html"], check=True, timeout=30)


def test_owner_plan_uses_receipt_after_it_leaves_daily_feed():
    from latency.owner_page import apply_release_receipts

    items = [
        {"n": "4.2", "state": "ok"},
        {"n": "4.3", "state": "wait", "label": "ждёт 4.12"},
        {"n": "4.4", "state": "run"},
        {"n": "4.5", "state": "stop"},
    ]
    original = {"stages": [{"items": items}]}
    receipt = {
        "id": "macro-jobs",
        "progress_key": "receipt",
        "submission_file": "20261204-1337Z-codex-claude-employment-market-and-source.md",
        "submitted_utc": "2026-12-04T13:37:00Z",
        "expected": "Записаны 16 корзин.",
    }
    plan = deepcopy(original)
    apply_release_receipts(plan, original, [{**receipt, "submission_file": None}])
    assert plan == original
    apply_release_receipts(plan, original, [receipt])
    expected = deepcopy(original)
    expected["stages"][0]["items"][1].update(
        state="ok", label="замер сдан", res=receipt["expected"]
    )
    assert plan == expected

    sports = {"stages": [{"items": [{"n": "5.11", "state": "run"}]}]}
    weekly = deepcopy(sports)
    apply_release_receipts(weekly, sports, [{**receipt, "id": "postgame-seventh-day"}])
    assert weekly == sports
    apply_release_receipts(weekly, sports, [{**receipt, "id": "postgame-paper"}])
    assert weekly["stages"][0]["items"][0]["state"] == "ok"

    reopened = deepcopy(original)
    reopened["stages"][0]["items"][1]["label"] = "ждёт повторного замера"
    plan = deepcopy(reopened)
    apply_release_receipts(plan, original, [receipt])
    assert plan == reopened

    week = {**receipt, "id": "source-recording", "expected": "Закончился сбор по всем семействам."}
    apply_release_receipts(plan, original, [week])
    assert plan["stages"][0]["items"][2] == {
        "n": "4.4", "state": "ok", "label": "замер сдан", "res": week["expected"],
    }


def test_completed_studies_follow_their_own_submission_receipts():
    from latency.owner_page import apply_release_receipts

    items = [{"n": step, "state": "run"} for step in ("5.6", "5.9", "5.10")]
    reviewed = {"stages": [{"items": items}]}
    assignments = json.loads((status.HERE / "panel_assignments.json").read_bytes())
    plan = deepcopy(reviewed)
    apply_release_receipts(plan, reviewed, assignments)
    replay, rewards, paper = plan["stages"][0]["items"]
    assert replay["state"] == rewards["state"] == "ok"
    assert "−$36,41" in replay["res"] and "95,19%" in rewards["res"]
    assert paper == items[2]


@pytest.mark.skipif(
    not os.getenv("PMLAB_TEST_PLAYWRIGHT"),
    reason="requires local owner-plan refs and a Node Playwright installation with Chromium",
)
def test_owner_remaining_first_screen(tmp_path, monkeypatch):
    import subprocess

    from latency import owner_page

    # Keep cloud rows and replace the Mac feed with known, overlapping inputs.
    active = dict(id="active", title="Активна со вчера", state="идёт", is_new=False)
    done = dict(id="done", title="Сдана за сутки", state="сдана", is_new=False)
    wait = dict(id="wait", title="Ожидает из плана", state="по плану", is_new=False)
    feed = dict(tasks=[done], backlog=[active], plan_backlog=[active, wait])
    monkeypatch.setattr(owner_page, "published_feed", lambda *_: (json.dumps(feed).encode(), feed))
    monkeypatch.setattr(owner_page, "_build", owner_page._build.__wrapped__)
    page_file = tmp_path / "owner.html"
    page_file.write_bytes(owner_page.render())
    script = """
        const {chromium} = require(process.env.PMLAB_TEST_PLAYWRIGHT);
        const assert = require('node:assert/strict');
        const url = process.argv[1];
        async function firstScreen(page, tab) {
            await page.locator('#view-' + tab).waitFor({state:'visible'});
            await page.locator('#state-switcher [data-v="left"][aria-pressed="true"]').waitFor();
            assert.deepEqual(await page.locator('[data-view]:visible').evaluateAll(
                nodes => nodes.map(n => n.id)), ['view-' + tab]);
            const visible = await page.locator('#view-' + tab).evaluate(view => {
                const summary = view.querySelector('.shown');
                const title = view.querySelector('.item .name, .frow .title') || summary;
                const firstLine = title.getClientRects()[0];
                const atTitle = document.elementFromPoint(firstLine.left + 2, firstLine.top + 4);
                return title.contains(atTitle) && title.getBoundingClientRect().bottom <= innerHeight
                    && summary.getBoundingClientRect().top >= document.querySelector('.bar').getBoundingClientRect().bottom;
            });
            assert.ok(visible, tab + ' results outside the viewport');
            const controls = await page.locator('#state-switcher button').evaluateAll(buttons =>
                buttons.map(button => {
                    const r = button.getBoundingClientRect(), style = getComputedStyle(button);
                    const point = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
                    return [button.firstChild.textContent.trim(), button.contains(point), style.backgroundColor];
                }));
            assert.deepEqual(controls.map(c => c[0]), ['Все','Осталось','В процессе','Готово']);
            assert.ok(controls.every(c => c[1]));
            assert.equal(new Set(controls.map(c => c[2])).size, 4);
        }
        async function checkShortcut(shortcut, href, count, scope, current) {
            const label = 'Осталось · ' + count;
            assert.equal(await shortcut.innerText(), label);
            assert.equal(await shortcut.getAttribute('href'), href);
            assert.equal(await shortcut.getAttribute('aria-label'), label + '. ' + scope);
            assert.equal(await shortcut.getAttribute('aria-current'), current ? 'true' : null);
        }
        (async () => {
            const browser = await chromium.launch({executablePath:process.env.PMLAB_TEST_CHROMIUM});
            try {
                for (const viewport of [{width: 320, height: 568}, {width: 1280, height: 800}]) {
                    const page = await browser.newPage({viewport, colorScheme: viewport.width === 320 ? 'dark' : 'light'});
                    await page.goto(url + '#main');
                    const mac = await page.evaluate(() => D.fresh.filter(r => r.who === 'Astra').map(r => [r.title, r.state]));
                    assert.deepEqual(mac.sort(), [['Активна со вчера','run'],['Сдана за сутки','ok'],['Ожидает из плана','wait']].sort());
                    assert.ok(await page.evaluate(() => D.fresh.some(row => row.who === 'облако')));
                    const shortcut = page.locator('#remaining-shortcut');
                    const planScope = 'Все ожидающие пункты общего плана';
                    const newsScope = 'Все ожидающие поручения вкладки «Новое»';
                    const counts = await page.evaluate(() => ({
                        plan: D.stages.flatMap(stage => stage.items)
                            .filter(row => ['wait','you'].includes(row.state)).length,
                        news: D.fresh.filter(row => row.remaining ?? ['wait','you'].includes(row.state)).length,
                    }));
                    await checkShortcut(shortcut, '#remaining', counts.plan, planScope, false);
                    await shortcut.click();
                    await firstScreen(page, 'plan');
                    assert.equal(new URL(page.url()).hash, '#remaining');
                    assert.equal(await page.locator('#view-plan .item').count(), counts.plan);
                    await checkShortcut(shortcut, '#remaining', counts.plan, planScope, true);
                    await page.evaluate(() => scrollTo(0, document.documentElement.scrollHeight));
                    await shortcut.click();
                    await firstScreen(page, 'plan');
                    await page.reload();
                    await firstScreen(page, 'plan');
                    const toNews = page.locator('#plan-shown a');
                    assert.equal(await toNews.innerText(), 'Осталось в поручениях · ' + counts.news);
                    await toNews.click();
                    await firstScreen(page, 'new');
                    const toPlan = page.locator('#nw-shown a');
                    assert.equal(await toPlan.innerText(), 'Осталось по общему плану · ' + counts.plan);
                    await toPlan.click();
                    await firstScreen(page, 'plan');
                    await page.locator('#tabs a[href="#new/remaining"]').click();
                    await firstScreen(page, 'new');
                    await checkShortcut(shortcut, '#new/remaining', counts.news, newsScope, true);
                    const rows = page.locator('#view-new .frow');
                    assert.equal(await rows.count(), counts.news);
                    const owner = page.locator('#view-new [data-g="nwho"]:not([data-v="all"])').first();
                    const ownerCount = Number(await owner.locator('.c').innerText());
                    await owner.click();
                    assert.equal(await rows.count(), ownerCount);
                    await checkShortcut(shortcut, '#new/remaining', counts.news, newsScope, false);
                    await shortcut.click();
                    await firstScreen(page, 'new');
                    assert.equal(await rows.count(), counts.news);
                    assert.equal(await page.locator('#view-new [data-g="nwho"][data-v="all"]')
                        .getAttribute('aria-pressed'), 'true');
                    await checkShortcut(shortcut, '#new/remaining', counts.news, newsScope, true);
                    await page.reload();
                    await firstScreen(page, 'new');
                    await checkShortcut(shortcut, '#new/remaining', counts.news, newsScope, true);
                    await page.goto(url + '#new');
                    await page.locator('#state-switcher [data-g="nstate"][data-v="all"][aria-pressed="true"]').waitFor();
                    await checkShortcut(shortcut, '#new/remaining', counts.news, newsScope, false);
                    await owner.click();
                    await shortcut.click();
                    await firstScreen(page, 'new');
                    assert.equal(new URL(page.url()).hash, '#new/remaining');
                    assert.equal(await rows.count(), counts.news);
                    await page.locator('#tabs a[href="#candidates"]').click();
                    await page.locator('#view-candidates').waitFor({state:'visible'});
                    await checkShortcut(shortcut, '#remaining', counts.plan, planScope, false);
                    await shortcut.click();
                    await firstScreen(page, 'plan');
                    assert.equal(new URL(page.url()).hash, '#remaining');
                    await page.goto(url + '#plan/remaining');
                    await firstScreen(page, 'plan');
                    await checkShortcut(shortcut, '#remaining', counts.plan, planScope, true);
                    await page.goto(url + '#new');
                    await page.locator('#view-new [data-g="nwho"][data-v="Astra"]').click();
                    for (const [key, text] of [['run','Активна со вчера'], ['ok','Сдана за сутки'], ['left','Ожидает из плана']]) {
                        await page.locator('#state-switcher [data-v="' + key + '"]').click();
                        assert.equal(await rows.count(), 1);
                        assert.ok((await rows.innerText()).includes(text));
                    }
                    await toPlan.click();
                    await toNews.click();
                    assert.equal(await rows.count(), counts.news);
                    // Simulate a feed with no tasks. Zero-count views stay selectable.
                    await page.evaluate(() => { D.fresh.length = 0; location.hash = 'new/ok'; });
                    const emptyDone = page.locator('#state-switcher [data-v="ok"][aria-pressed="true"]');
                    await emptyDone.waitFor();
                    assert.equal(await emptyDone.locator('.c').innerText(), '0');
                    assert.equal(await rows.count(), 0);
                    await page.locator('#state-switcher [data-v="left"]').click();
                    await firstScreen(page, 'new');
                    await page.close();
                }
            } finally { await browser.close(); }
        })().catch(error => { console.error(error); process.exitCode = 1; });
    """
    subprocess.run(["node", "-e", script, page_file.as_uri()], check=True, timeout=45)
