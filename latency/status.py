"""Read the local Mac research services. No requests to the exchange."""

import argparse
from contextlib import closing
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import hashlib
import json
import os
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

from latency.tape_sweep.fetch import status as tape_status
from latency import owner_page, panel_feed
from latency.dated_records.quota import status as dated_quota_status
from latency.disk_policy import DATA_LIMIT, RECORDER_STOP
from latency.forward_paper.ticket_closure import heartbeat_leads
from latency.sources.watcher import END as SOURCE_END
from latency.panel_progress import season_selection_counts, two_day_replay_counts

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
HOST, PORT = "127.0.0.1", 8769
LABEL = "lab.polymarket.status"
ZONE = ZoneInfo("Europe/Belgrade")
BASE = "lab.polymarket."
NAMES = (
    "c8-tapes",
    "c5-sources",
    "c5-sources.daily",
    "c4-legacy",
    "forward-paper",
    "release-market",
    "nhl-forward",
)
JOURNAL = "https://github.com/alloben812/polymarket-lab/tree/journal/journal"
JOURNAL_FILES = HERE.parent.with_name("polymarket-lab-journal-codex") / "journal"


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def db_read(path):
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    return db


def shared_disk_sample():
    try:
        with closing(db_read(DATA / "disk-observations.sqlite")) as db:
            row = db.execute("SELECT ns, allocated FROM observations ORDER BY ns DESC LIMIT 1").fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    return dict(allocated_bytes=row["allocated"], guard_bytes=RECORDER_STOP,
                quota_bytes=DATA_LIMIT, observed_ms=row["ns"] // 1_000_000)


def reviewed_btc_capture(operation, run_dir):
    if (
        operation.get("phase") != "needs_review"
        or operation.get("reason") != "recording_or_replay_failed_validation"
    ):
        return False
    audit = read(HERE / "forward_paper/third-candle-audit.json")
    if not audit.get("b6_sha256") or any(
        not audit.get(k) or operation.get(k) != audit[k] for k in ("runtime", "run")
    ):
        return False
    try:
        evidence = (run_dir / operation["run"] / "b6-evidence.json").read_bytes()
    except OSError:
        return False
    return hashlib.sha256(evidence).hexdigest() == audit["b6_sha256"]


def n(value):
    return "—" if value is None else f"{int(value):,}".replace(",", " ")


def local(stamp):
    return (
        datetime.fromtimestamp(stamp, ZONE).strftime("%d.%m.%Y %H:%M:%S")
        if stamp
        else "—"
    )


def jobs():
    output = subprocess.run(
        ["/bin/launchctl", "list"],
        capture_output=True,
        text=True,
        timeout=3,
        check=True,
    ).stdout
    result = {}
    for line in output.splitlines():
        bits = line.split()
        if len(bits) == 3 and bits[2].startswith(BASE):
            result[bits[2][len(BASE) :]] = int(bits[0]) if bits[0].isdigit() else None
    return result


def modified(path):
    try:
        return path.stat().st_mtime if path else 0
    except OSError:
        return 0


def journal_entries():
    entries = []
    for direction, pattern in (
        ("Отчёт Codex", "*Z-codex-*.md"),
        ("Входящее для Codex", "*Z-*-codex-*.md"),
    ):
        for path in sorted(JOURNAL_FILES.glob(pattern), reverse=True):
            prefix = path.name.split("-")[:2]
            try:
                moment = datetime.strptime("-".join(prefix), "%Y%m%d-%H%MZ").replace(
                    tzinfo=UTC
                )
            except ValueError:
                continue
            entries.append(
                dict(
                    label=direction,
                    when=moment.astimezone(ZONE).strftime("%d.%m %H:%M"),
                    url=JOURNAL.replace("/tree/", "/blob/") + "/" + path.name,
                )
            )
            break
    return entries


def snapshot():
    now = time.time()
    processes = jobs()
    items = []

    def add(
        plan,
        name,
        job,
        numbers,
        detail,
        stamp=0,
        tolerance=0,
        phase=None,
        tone="ok",
        progress=None,
        withdrawn=False,
        working_between_samples=False,
        paused_for_disk=False,
    ):
        pid = processes.get(job)
        if paused_for_disk:
            phase, tone = "пауза по диску", "warn"
        elif phase is None:
            if not pid:
                phase, tone = "остановлена", "warn"
            elif not stamp:
                phase, tone = "пока нет данных", "idle"
            elif tolerance and (now - stamp > tolerance or stamp - now > 5):
                phase, tone = "данные устарели", "warn"
            else:
                phase = "работает"
        elif not pid and tone not in {"finished", "warn", "scheduled"}:
            phase, tone = "остановлена", "warn"
        work_state = (
            "active"
            if tone == "ok" or (pid and working_between_samples and not paused_for_disk)
            else "remaining"
        )
        if withdrawn:
            work_state = "withdrawn"
        elif tone == "finished":
            work_state = "done"
        items.append(
            dict(
                plan=plan,
                name=name,
                state=phase,
                tone={"finished": "ok", "scheduled": "idle"}.get(tone, tone),
                work_state=work_state,
                numbers=numbers,
                detail=detail,
                last=local(stamp),
                proc=f"PID {pid}" if pid else "—",
                progress=progress,
            )
        )

    try:
        with closing(db_read(DATA / "tape_sweep/state.sqlite")) as db:
            tape = tape_status(db)
    except sqlite3.Error:
        tape = {}
    done, total = tape.get("complete"), tape.get("markets")
    phase = None
    tone = "ok"
    if tape.get("stop"):
        phase, tone = "остановлена на проверку", "warn"
    elif tape.get("analysis") == "complete":
        phase, tone = "расчёт завершён", "finished"
    elif total and done == total:
        phase, tone = "загрузка завершена", "finished"
    elif tape.get("wait_until", 0) > now:
        phase, tone = "пауза API", "idle"
    tape_detail = f"{n(tape.get('rows_seen'))} строк · {n(tape.get('pages'))} страниц · {n(tape.get('http_429'))} ответов 429"
    if tape.get("analysis") == "complete":
        summary = read(DATA / "tape_sweep/analysis/out/summary.json")
        if isinstance(summary.get("families_passing"), list):
            tape_detail += f". Все критерии прошли {len(summary['families_passing'])} из {n(summary.get('families'))} семейств."
    add(
        "3.3",
        "Загрузка лент сделок",
        "c8-tapes",
        f"{n(done)} из {n(total)} рынков",
        tape_detail,
        float(tape.get("last") or 0),
        60,
        phase,
        tone,
        done / total if total and done is not None else None,
    )

    hours_dir = DATA / "book_gate/hours"
    full = read(hours_dir / "status.json")
    archive = read(DATA / "book_gate/latest.json")
    closure = read(hours_dir / "closed.json")
    closed_archive = closure.get("state") == "closed_after_first_hour"
    if closed_archive:
        active_archive = bool(processes.get("c6-nhl-archive"))
        add(
            "3.5",
            "Сверка архивного часа НХЛ",
            "c6-nhl-archive",
            "Часть (а) принята по первому часу",
            f"Сигналов — {n(closure.get('events'))}, модельных исполнений — {n(closure.get('filled'))}. "
            f"Снято с расчёта часов — {n(closure.get('canceled_hours'))}.",
            modified(hours_dir / "closed.json"),
            phase="лишний процесс" if active_archive else "проверка завершена",
            tone="warn" if active_archive else "finished",
        )
    elif full:
        state = full.get("state")
        count = len(list(hours_dir.glob("????-??-??T??.json")))
        detail = (
            f"Целевой час {full.get('target_hour', '—')} UTC. "
            f"Читается {full.get('archive_hour', '—')} UTC. "
            f"Получено за этот расчёт — {n(full.get('network_bytes'))} байт. "
            "Счётчик обновляется перед чтением очередного архивного файла."
        )
        if state == "failed":
            detail = full.get("reason") or "Расчёт остановился с ошибкой."
        elif state == "finished":
            detail = "Сопоставление с контролем — 99 событий, 65 исполнений и 353 доллара по оценке середины стакана."
        add(
            "3.5",
            "Сверка пяти архивных часов НХЛ",
            "c6-nhl-archive",
            f"Часовых отчётов — {count} из 5",
            detail,
            (full.get("checked_ms") or 0) / 1000,
            phase={
                "running": "идёт расчёт",
                "failed": "ошибка расчёта",
                "finished": "расчёт завершён",
            }.get(state),
            tone="warn"
            if state == "failed"
            else "finished"
            if state == "finished"
            else "ok",
            progress=count / 5,
        )
    elif archive:
        result = archive.get("result", {})
        state = archive.get("state")
        if (
            state == "running"
            and type(archive.get("pid")) is int
            and archive["pid"] > 0
        ):
            pid = archive["pid"]
            cmd = subprocess.run(
                ["/bin/ps", "-p", str(pid), "-o", "command="],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if "latency.book_gate.one_market" in cmd.stdout:
                processes["book-gate"] = pid
        add(
            "3.5",
            "Независимый повтор архива",
            "book-gate",
            f"Один рынок · строк — {n(result.get('rows'))} · исполнений в модели — {n(result.get('filled'))}",
            f"Рынок {archive.get('slug', '—')}, час {archive.get('hour', '—')} UTC. Для сверки по протоколу нужны пять полных часов.",
            (archive.get("checked_ms") or 0) / 1000,
            phase={
                "measured": "проба завершена",
                "failed": "ошибка пробы",
                "running": "идёт проверка",
            }.get(state),
            tone="finished"
            if state == "measured"
            else "warn"
            if state == "failed"
            else "ok",
        )

    sources = DATA / "sources"
    src = read(sources / "worker-status.json")
    # A ten-minute segment records its start once; use the actual gzip writer for freshness.
    folders = sorted(
        (p for p in sources.glob("[0-9]*") if p.name.isdigit()),
        key=lambda p: int(p.name),
        reverse=True,
    )[:2]
    state = src.get("state")
    phase = {
        "disk_guard": "пауза по диску",
        "error": "ошибка источника",
        "no_targets": "ожидает рынков",
    }.get(state)
    tone = "warn" if state in {"disk_guard", "error"} else "idle" if phase else "ok"
    detail = "Время показывает последнюю запись стакана."
    freshness_seconds = 90
    last = 0
    if folders:
        latest = folders[0]
        last = modified(latest / "book.jsonl.gz")
        ended = read(latest / "done.json").get("end")
        if not ended and not last and len(folders) > 1:
            ended = read(folders[1] / "done.json").get("end")
        if ended:
            last = ended / 1000
            detail = "Время показывает конец последнего завершённого интервала."
            if not phase and -5 <= now - last <= freshness_seconds:
                phase, tone = "ждёт следующей записи стакана", "idle"
    if now >= SOURCE_END and not processes.get("c5-sources") and (src or folders):
        phase, tone = "период записи завершён", "finished"
        detail += f" Окно завершилось {datetime.fromtimestamp(SOURCE_END, UTC):%d.%m в %H:%M} UTC."
    add(
        "4.4",
        "Источники и стаканы",
        "c5-sources",
        f"{n(src.get('markets'))} рынков",
        f"Семейств в подписке — {n(len(src['families']) if 'families' in src else None)}. {detail}",
        last,
        freshness_seconds,
        phase,
        tone,
        working_between_samples=phase == "ждёт следующей записи стакана",
    )

    intervals = list((sources / "reduced").glob("*.json"))
    reduced_at = modified(max(intervals, key=lambda f: f.name, default=None))
    last_day = datetime.fromtimestamp(SOURCE_END - 1, UTC).date()
    published_at = modified(sources / f"{last_day}.published")
    phase, tone = None, "ok"
    detail = "Каждый интервал длится 10 минут. Сводка публикуется раз в сутки."
    if now >= SOURCE_END:
        if published_at:
            phase, tone = "последняя суточная сводка опубликована", "finished"
            detail = f"Время показывает публикацию отчёта за {last_day} UTC."
        elif processes.get("c5-sources.daily"):
            phase, tone = "ждёт последней суточной публикации", "scheduled"
            detail = f"Период сбора завершён. Ожидается квитанция за {last_day} UTC."
    add(
        "4.4",
        "Обработка записи и суточная сводка",
        "c5-sources.daily",
        f"Обработано интервалов — {n(len(intervals))}",
        detail,
        published_at or reduced_at,
        25 * 60,
        phase,
        tone,
    )

    legacy = DATA / "c4-legacy"
    operation = read(legacy / "status.json")
    run_dir = legacy / "runs" / operation.get("runtime", "_")
    runs = sorted(run_dir.glob("*/status.json"), key=lambda f: f.parent.name)
    active = read(runs[-1]) if runs else {}
    seen = active.get("ws_events", {})
    since = active.get("start_ns", 0) / 1e9
    phase = operation.get("phase")
    assessment = read(legacy / "assessments-131" / (run_dir.name + ".json"))
    if not assessment:
        assessment = read(legacy / "assessments" / (run_dir.name + ".json"))
    if assessment.get("runtime") != run_dir.name:
        assessment = {}
    evidence = assessment or operation
    if (
        phase in {"reported", "needs_review", "collecting_more"}
        and assessment
        and (not operation.get("run") or operation["run"] in assessment.get("runs", []))
    ):
        phase = assessment["phase"]
    if phase == "reported" and (
        evidence.get("b6_accepted") is not True
        or (
            assessment
            and operation.get("run")
            and operation["run"] not in assessment.get("runs", [])
        )
    ):
        phase = "verify_evidence"
    friendly = {
        "replay": "сверка повтора",
        "needs_review": "требует проверки",
        "reported": "проверка завершена",
        "verify_evidence": "ожидает проверки критериев",
        "protected_window": "окно макрорелиза",
        "disk_guard": "пауза по диску",
        "refused": "источник отказал",
        "failed": "ошибка",
        "collecting_more": "сбор следующих окон",
    }
    outcome = {
        "clock_flagged_windows_only": f"Окон с превышением погрешности часов — {n(evidence.get('observed_windows_including_clock_warnings'))}. В зачёте только окна с подтверждённым временем.",
        "no_observed_live_intent": "В проверенной записи правило ещё не выдало намерение.",
        "fewer_than_12_resolved_windows": "Для приёмки нужны 12 полных окон с исходом.",
        "recording_or_replay_failed_validation": "Нужна проверка записи и независимого повтора.",
        "missing_window_depth_evidence": "Не хватает данных о глубине по сторонам окна.",
    }.get(evidence.get("reason"), "")
    acceptance = read(DATA / "c4-legacy/coordinator-acceptance.json")
    btc_reviewed = bool(
        acceptance.get("accepted") and reviewed_btc_capture(operation, run_dir)
    )
    if acceptance.get("accepted"):
        outcome = f"Регистратор принят с {n(acceptance.get('qualified_windows'))} окнами."
    if btc_reviewed:
        phase = "capture_reviewed"
        friendly[phase] = "проверка завершена с замечаниями"
        outcome += " Четыре часа архива сверены. В дополнительной записи 510 строк не прошли проверку времени свечи. Исполнений в модели — 0."
    if "windows_without_binance_calibration" in evidence:
        outcome += f" Без подтверждения часов Binance — {n(evidence.get('windows_without_binance_calibration'))} окон."
    scheduled_wait = (
        phase == "collecting_more"
        and "c4-legacy" in processes
        and not processes["c4-legacy"]
    )
    if scheduled_wait:
        friendly["collecting_more"] = "ждёт следующего запуска"
    add(
        "5.2",
        "Проверка регистратора BTC 5 мин",
        "c4-legacy",
        f"{n(seen.get('book'))} снимков · {n(seen.get('last_trade_price'))} сделок рынка",
        (
            f"Старт {local(since)} · разрывов {n(active.get('counts', {}).get('gap', 0) if active else None)} · сообщений об исходах {n(active.get('counts', {}).get('resolution', 0) if active else None)} · полных окон по отчёту {n(evidence.get('resolved_windows'))}. {outcome}"
        ).strip(),
        active.get("updated_ns", 0) / 1e9,
        30,
        None if phase == "recording" else friendly.get(phase, phase),
        "finished"
        if phase in {"reported", "capture_reviewed"}
        else "scheduled"
        if scheduled_wait
        else "warn"
        if phase
        in {"needs_review", "disk_guard", "refused", "failed", "verify_evidence"}
        else "idle"
        if phase not in {"recording", "replay"}
        else "ok",
    )

    forward = DATA / "forward-paper"
    paper = read(forward / "status.json")
    counters = paper.get("counters", {})
    fills = None
    try:
        with closing(db_read(forward / "reports.sqlite")) as db:
            fills = db.execute(
                "SELECT count(*) FROM records WHERE status='filled'"
            ).fetchone()[0]
    except sqlite3.Error:
        pass
    stamp = paper.get("feeds", {}).get("market", 0) / 1000
    state = paper.get("state")
    closed = heartbeat_leads(paper, forward / "decisions.sqlite")
    btc_total = counters.get("binance", 0)
    late = f"{counters.get('binance_late', 0) / btc_total:.2%}" if btc_total else "—"
    add(
        "5.3",
        "Запись рынков после закрытия бумажной торговли" if closed == [1, 2, 3] else "Бумажная торговля",
        "forward-paper",
        f"{n(paper.get('subscribed'))} токенов · {n(counters.get('market'))} кадров рынка",
        f"Бумажных исполнений в учёте — {n(fills)}. После запуска поздно пришло {late} сделок BTCUSDT. "
        + (
            "Все три правила закрыты для новых билетов. Запись рыночных данных ведётся отдельно."
            if closed == [1, 2, 3]
            else "Стратегии 1 и 2 закрыты. По дневным крипторынкам идёт предварительный сбор."
            if closed == [1, 2]
            else "Статус закрытия билетов временно недоступен."
            if closed is None
            else "Кадры считаются с последнего запуска."
        ),
        stamp,
        30,
        None
        if state == "recording"
        else {"protected": "окно макрорелиза", "disk": "пауза по диску"}.get(
            state, state
        ),
        "warn" if state == "disk" else "idle" if state != "recording" else "ok",
    )

    release_names = {
        "jolts": "Вакансии США",
        "employment": "Занятость США",
        "fomc": "ФРС",
        "cpi": "Инфляция США",
    }
    market_windows = [
        (
            datetime.fromisoformat(event["at"].replace("Z", "+00:00")).timestamp(),
            event["id"],
        )
        for event in read(HERE / "calendar.json").get("events", [])
        if event["id"] in release_names and event["sides"] == ["market"]
    ]
    upcoming = [(start, key) for start, key in market_windows if start + 300 > now]
    if upcoming:
        t, key = min(upcoming)
        active_window = t - 120 <= now < t + 300
        add(
            "4.2 / 4.3",
            "Рыночная сторона макрорелизов",
            "release-market",
            release_names[key] + " · " + local(t)[:16],
            f"Окно записи {local(t - 120)[11:16]}–{local(t + 300)[11:16]} по Белграду.",
            phase="по расписанию сейчас окно" if active_window else "ждёт окна",
            tone="ok" if active_window else "idle",
        )
    else:
        add(
            "4.2 / 4.3",
            "Рыночная сторона макрорелизов",
            "release-market",
            "Окна в календаре закончились"
            if market_windows
            else "Нет подтверждённых окон",
            "Результаты — в журнале проекта."
            if market_windows
            else "Расписание ещё не получено.",
            phase="вне окна" if market_windows else "ожидает расписания",
            tone="scheduled",
            withdrawn=bool(market_windows),
        )

    hockey = read(DATA / "nhl/status.json")
    stamp = (hockey.get("checked_ms") or 0) / 1000
    next_capture = (hockey.get("next_capture_ms") or 0) / 1000
    next_qualifying = (hockey.get("next_qualifying_capture_ms") or 0) / 1000
    state = hockey.get("state")
    nhl_phases = {
        "waiting": "ждёт начала записи",
        "protected": "пауза на время макрорелиза",
        "disk_guard": "пауза по диску",
        "rate_limited": "пауза после ограничения частоты",
        "stopped": "запись остановлена",
        "schedule_error": "ошибка расписания",
    }
    hockey_failed = state == "protocol_failed"
    if hockey_failed:
        active_hockey = bool(processes.get("nhl-forward"))
        add(
            "5.5",
            "Запись рынков НХЛ",
            "nhl-forward",
            "Зачётных игр в расписании — 0",
            "Историческая проверка 5.4 завершилась убытком. Техническая запись Ottawa–Nashville сохранена.",
            stamp,
            phase="лишний процесс" if active_hockey else "снято по протоколу",
            tone="warn" if active_hockey else "finished",
            withdrawn=not active_hockey,
        )
    else:
        add(
            "5.5",
            "Запись рынков НХЛ",
            "nhl-forward",
            f"В расписании — {n(hockey.get('scheduled'))}, из них зачётных — {n(hockey.get('qualifying_scheduled'))} · в записи — {n(hockey.get('active'))}",
            f"Ближайшая запись — {local(next_capture)}. Зачётная — {local(next_qualifying)}. Получено сообщений — {n(hockey.get('frames'))}.",
            stamp,
            300,
            nhl_phases.get(state),
            "warn"
            if state in {"disk_guard", "stopped", "rate_limited", "schedule_error"}
            else "idle"
            if state in nhl_phases
            else "ok",
        )

    tracked = [job for job in NAMES if job != "nhl-forward" or not hockey_failed]
    if btc_reviewed and not processes.get("c4-legacy"):
        tracked.remove("c4-legacy")
    if not closed_archive and full.get("state") == "running":
        tracked.append("c6-nhl-archive")
    lead_dir = DATA / "lead3-archive"
    if (lead_dir / "catalog.sqlite").is_file():
        try:
            with closing(db_read(lead_dir / "catalog.sqlite")) as db:
                from latency.lead3_archive.catalog import status as catalog_status

                counts = catalog_status(db)
        except sqlite3.Error:
            counts = {}
        days = counts.get("days")
        full_catalog = days == 105
        if not full_catalog:
            tracked.append("c10-catalog")
        add(
            "5.6",
            "Каталог крипторынков для архивного теста",
            "c10-catalog",
            f"Обработано суток — {n(days)} из 105 · рынков — {n(counts.get('markets'))}",
            f"Страниц Gamma — {n(counts.get('pages'))}.",
            modified(lead_dir / "catalog.sqlite-wal")
            or modified(lead_dir / "catalog.sqlite"),
            phase="каталог готов" if full_catalog else None,
            tone="finished" if full_catalog else "ok",
        )
        replay = read(lead_dir / "status.json")
        stage = replay.get("stage")
        done = len(list((lead_dir / "days").glob("????-??-??.json")))
        reconciled = (lead_dir / "reconciled-stop.json").is_file()
        if stage != "complete" and not reconciled:
            tracked.append("c10-replay")
        transfer = replay.get("file") or replay.get("archive_hour") or replay.get("day")
        if replay.get("bytes") is not None:
            transfer = f"{transfer} · получено за запуск {n(replay['bytes'])} байт."
        add(
            "5.6",
            "Зацепка 3 на архивных стаканах",
            "c10-replay",
            f"Суточных отчётов — {n(done)} из 105",
            "Сверены 20 строк. У 18 рынков с вопросом на одну дату есть тег weekly. Новый расчёт учитывает дату в вопросе."
            if reconciled
            else str(
                replay.get("reason") or transfer or "Ожидается первый архивный час."
            ),
            (replay.get("checked_ms") or 0) / 1000,
            30 * 60,
            phase="сверка завершена"
            if reconciled
            else {"complete": "расчёт завершён", "halted": "расчёт остановлен"}.get(
                stage
            ),
            tone="finished"
            if reconciled
            else {"complete": "finished", "halted": "warn"}.get(stage, "ok"),
        )
    if tape.get("analysis") == "complete":
        tracked = [job for job in tracked if job != "c8-tapes"]
    full_db = DATA / "tape_sweep/full.sqlite"
    if full_db.is_file():
        try:
            with closing(db_read(full_db)) as db:
                verified = db.execute("SELECT COUNT(*) FROM verified").fetchone()[0]
        except sqlite3.Error:
            verified = None
        completed = total and verified == total
        if not completed:
            tracked.append("c8-full-tapes")
        add(
            "3.3",
            "Проверка и сохранение полных лент",
            "c8-full-tapes",
            f"Полностью сверено рынков — {n(verified)} из {n(total)}",
            "Основной результат по 82 семействам опубликован. Дополнительный расчёт использует строки и за пределом 4 000."
            if tape.get("analysis") == "complete"
            else "Сверка публичных страниц с сохранёнными лентами.",
            max(modified(full_db), modified(Path(str(full_db) + "-wal"))),
            900,
            phase="полные ленты сохранены" if completed else None,
            tone="finished" if completed else "ok",
        )
    season_path = DATA / "book_gate/part-b/status.json"
    season = read(season_path)
    stale_path = DATA / "archive_compare/stale/scan-status.json"
    stale = read(stale_path)
    revised_path = lead_dir / "semantic-2051/status.json"
    revised = read(revised_path)
    replay_detail = (
        f"Обработка UTC — {revised.get('hour') or revised.get('day') or '—'} · "
        f"запросов за текущий запуск — {n(revised.get('requests'))}."
    )
    if revised.get("stage") == "complete":
        verdict = read(revised_path.with_name("result.json"))
        bbo = verdict.get("prefix_bbo", {})
        if bbo and verdict.get("observed_fourth_loss"):
            replay_detail = (
                f"Совпадение лучших цен до четвёртой убыточной покупки — "
                f"{n(bbo.get('matched', 0))}/{n(sum(bbo.values()))}. "
                f"Порог — 97%. Неизмеримых опросов до этой покупки — "
                f"{n(verdict.get('unmeasured_polls_through_observed_cutoff'))}."
            )
    extras = [
        (
            "3.5б",
            "Отбор восьми часов по обороту",
            "c6b-season",
            season_path,
            season,
            season_selection_counts(season_path.parent, season.get("scope")),
            "Текущий час UTC — " + str(season.get("hour", "—")),
        ),
        (
            "3.7",
            "Полнота архива по минутам",
            "c11-archive-coverage",
            stale_path,
            stale,
            f"Час UTC — {stale.get('hour', '—')} · групп строк {n(stale.get('row_group'))} из {n(stale.get('groups'))}",
            "Проверяются 26 и 31 августа и 3 сентября, отдельно по рынкам и категориям.",
        ),
        (
            "5.6",
            "Крипторынки с вопросом на одну дату",
            "c10-semantic-2051",
            revised_path,
            revised,
            two_day_replay_counts(revised_path.parent),
            replay_detail,
        ),
    ]
    for plan, title, job, path, state, numbers, detail in extras:
        if not state:
            continue
        phase = state.get("stage") or state.get("state")
        done = phase in {"complete", "finished"}
        blocked = phase in {"halted", "failed", "needs_review", "refused"}
        if not done and not blocked:
            tracked.append(job)
        add(
            plan,
            title,
            job,
            numbers,
            detail,
            modified(path),
            1800,
            phase="расчёт завершён"
            if done
            else "требует проверки"
            if blocked
            else None,
            tone="finished" if done else "warn" if blocked else "ok",
            paused_for_disk=phase in {"disk_guard", "disk_pause"},
        )
    fade_path = DATA / "round1_fade/status.json"
    fade = read(fade_path)
    fade_job = "round1-soccer-fade"
    if fade and (fade_job in processes or fade.get("stage") == "complete"):
        stage = fade.get("stage")
        waits = {
            "waiting_for_catalog": "ждёт каталог матчей",
            "protected_macro_window": "пауза на время макрорелиза",
            "disk_guard": "пауза по диску",
            "local_stop": "остановлена",
            "refused": "источник отказал",
        }
        if stage != "complete":
            tracked.append(fade_job)
        add(
            "9.3",
            "Футбол топ-лиг: покупка против первого скачка",
            fade_job,
            f"Полных часов — {n(fade.get('processed_hours'))}/1 048 · частичных — {n(fade.get('partial_hours', 0))} · пропущено — {n(fade.get('skipped_hours'))}",
            f"Текущий час UTC — {fade.get('current_hour') or '—'}. Для вывода нужны минимум 300 проверенных часов.",
            modified(fade_path),
            900,
            phase="расчёт завершён" if stage == "complete" else waits.get(stage),
            tone="finished"
            if stage == "complete"
            else "scheduled"
            if stage in waits
            else "ok",
        )
    rewards = read(DATA / "rewards/status.json")
    if rewards:
        sample = rewards.get("last", {})
        stage = rewards.get("state")
        recording = stage in {"capturing", "recording"}
        finalizing = stage == "capture_finished_waiting_for_report"
        if recording or finalizing:
            tracked.append("rewards")
        phase = None
        tone = "ok"
        detail = "Охват последней записанной минуты."
        if finalizing:
            phase = "подводит итоги суток"
            detail += " Сборщик завершил запись и проверяет суточный отчёт и полноту ленты сделок."
        elif stage == "completed":
            phase, tone = "запись завершена", "finished"
        elif not recording:
            phase, tone = stage, "scheduled"
        add(
            "C-12",
            "Награды за ликвидность",
            "rewards",
            f"Стаканы обеих сторон — {n(sample.get('both_books'))} из {n(sample.get('eligible'))} рынков",
            detail,
            (sample.get("finished_ms") or 0) / 1000,
            180,
            phase=phase,
            tone=tone,
        )
    quoter = read(DATA / "rewards/quoter/status.json")
    if quoter:
        tracked.append("rewards-quoter")
        missing_books = quoter.get("reason") == "missing_recent_book"
        add(
            "5.10",
            "Бумажные заявки на рынках с наградами",
            "rewards-quoter",
            f"Рынков в часовой корзине — {n(quoter.get('roster'))} · пригодны сейчас — {n(quoter.get('proposed'))} · минут с решением — {n(quoter.get('decisions'))}",
            f"Бумажный бюджет $200. Минут бумажного учёта — {n(quoter.get('accounted'))}, включая минуты с пропусками ленты.",
            (quoter.get("updated_ms") or 0) / 1000,
            190,
            phase="ждёт свежих стаканов" if missing_books else None,
            tone="scheduled" if missing_books else "ok",
        )
    continuation = read(DATA / "rewards/quoter/capture-status.json")
    if continuation:
        tracked.append("rewards-quoter-capture")
        waiting = continuation.get("state") in {
            "waiting_for_campaign",
            "waiting_for_boundary",
        }
        add(
            "5.10",
            "Продолжение записи после первых 24 часов",
            "rewards-quoter-capture",
            f"Запросов после запуска — {n(continuation.get('requests_this_process'))}",
            "До 1 декабря 21:45 по Белграду данные поступают от текущего сборщика."
            if waiting
            else "Продление минутной записи для бумажного счёта.",
            continuation.get("updated_utc_s") or 0,
            180,
            phase="ждёт окончания первых суток"
            if waiting and processes.get("rewards-quoter-capture")
            else None,
            tone="scheduled" if waiting else "ok",
            paused_for_disk=(continuation.get("last") or {}).get("reason") == "disk_guard",
        )
    sample = read(DATA / "rewards/quoter/sample-status.json")
    if sample:
        tracked.append("rewards-quoter-sample")
        waiting_phase = {"empty_roster": "ждёт рынков для проверки",
                         "no_decision": "ждёт решения"}.get(sample.get("status"))
        add(
            "5.10",
            "Стаканы выбранных рынков к 30-й секунде",
            "rewards-quoter-sample",
            f"Проверено пар — {n(sample.get('valid_pairs'))} из {n(sample.get('requested_markets'))}",
            "Используется только ответ, полученный к сроку. Опоздания остаются в журнале.",
            (sample.get("finished_ms") or 0) / 1000,
            190,
            phase=waiting_phase, tone="scheduled" if waiting_phase else "ok",
            paused_for_disk=sample.get("status") == "disk_guard",
        )
    settlement = read(DATA / "rewards/quoter/settlements/status.json")
    if settlement:
        add(
            "5.10",
            "Подтверждение исходов открытых бумажных позиций",
            None,
            f"Позиций под наблюдением — {n(settlement.get('tracked'))}",
            "Служба проверяет необходимость публичного запроса каждые 15 минут.",
            settlement.get("at") or 0,
            phase="ожидает закрытия рынков"
            if settlement.get("state") == "waiting"
            else settlement.get("state"),
            tone="scheduled",
            paused_for_disk=settlement.get("state") == "disk_guard",
        )
    dated = DATA / "dated-records"
    inventory = read(dated / "catalog-status.json")
    if inventory:
        job = "dated-records-catalog"
        current = inventory.get("stage") == "enumerated"
        if processes.get(job):
            tracked.append(job)
        add(
            "RND2-02 / 04",
            "Обновление списка рынков",
            job,
            f"Событий — {n(inventory.get('events'))} · рынков — {n(inventory.get('markets'))}",
            "Список охватывает три города и три годовые публикации.",
            modified(dated / "catalog-status.json"),
            phase=("обновляет каталог" if processes.get(job) else "между проверками")
            if current else "ожидает полной проверки каталога",
            tone="ok" if current and processes.get(job) else "scheduled",
            paused_for_disk=inventory.get("reason") == "Deferred: disk_guard",
        )
    stream = read(dated / "recorder/status.json")
    if stream:
        tracked.append("dated-records")
        studies = stream.get("by_study", {})
        annual = studies.get("RND2-02", {})
        rain = studies.get("RND2-04", {})
        streaming = stream.get("state") == "streaming"
        add(
            "RND2-02 / 04",
            "Стаканы и сделки годовых списков и осадков",
            "dated-records",
            f"Годовые списки — {n(annual.get('seeded_markets'))} из {n(annual.get('markets'))}"
            f" · осадки — {n(rain.get('seeded_markets'))} из {n(rain.get('markets'))}",
            f"Рынки с исходным стаканом. Сообщений о сделках — {n(stream.get('trades'))},"
            f" разрывов — {n(stream.get('gaps'))}.",
            modified(dated / "recorder/status.json"),
            60,
            phase=None if streaming else "ожидает записи",
            tone="ok" if streaming else "scheduled",
            paused_for_disk=stream.get("state") == "disk_guard",
        )
    weather = read(dated / "iem/status.json")
    if weather:
        weather_state = weather.get("state")
        paused_for_disk = False
        if weather_state == "window_complete":
            phase, tone = "окно наблюдения завершено", "finished"
            detail = "Для полученных текстов сохранены время выпуска и время первого ответа Mac."
        elif weather_state == "window_complete_missing_monthly":
            phase, tone = "окно завершено с пропусками", "scheduled"
            missing = ", ".join(weather.get("missing_monthly") or [])
            detail = "Окно наблюдения завершено. Не все месячные отчёты получены."
            if missing:
                detail = f"Окно наблюдения завершено. Не получены месячные отчёты {missing}."
        else:
            tracked.append("dated-records-iem")
            healthy = weather_state in {"polling", "observing"}
            phase = None if healthy else "приём отчётов приостановлен"
            tone = "ok" if healthy else "scheduled"
            detail = "Сохраняются время выпуска и первый ответ Mac с каждым текстом."
            paused_for_disk = weather.get("reason") == "research_disk_quota" and not healthy
        add(
            "RND2-04",
            "Отчёты метеослужбы США через IEM",
            "dated-records-iem",
            f"Текстов — {n(weather.get('products'))} · за ноябрь — {n(weather.get('november_products'))}",
            detail,
            modified(dated / "iem/status.json"),
            900,
            phase=phase,
            tone=tone,
            paused_for_disk=paused_for_disk,
        )
    sports = DATA / "postgame"
    sport_capture = read(sports / "capture-status.json")
    if sport_capture:
        tracked.append("postgame-capture")
        streaming = sport_capture.get("state") == "streaming"
        add(
            "5.11", "Запись рынков после матча", "postgame-capture",
            f"Стаканы двух исходов — {n(sport_capture.get('seeded_markets'))} из {n(sport_capture.get('active_markets'))} рынков",
            "Сделок в ленте — " + n(sport_capture.get("events", {}).get("last_trade_price", 0)),
            (sport_capture.get("last_data_ns") or 0) / 10**9, 90,
            phase=None if streaming else "ожидает котировок", tone="ok" if streaming else "scheduled",
            paused_for_disk=sport_capture.get("state") == "disk_guard",
        )
    paper_health = read(sports / "paper-health.json")
    paper = read(sports / "paper-status.json")
    if paper:
        tracked.append("postgame-paper")
        following = paper_health.get("state") == "following" and bool(paper.get("last_segment"))
        add(
            "5.11", "Бумажные заявки после матча", "postgame-paper",
            f"Сигналов — {n(paper.get('signals'))} · проверено сегментов — {n(paper.get('coverage', {}).get('segments'))} "
            f"· общих разрывов записи — {n(paper.get('coverage', {}).get('gaps'))}",
            "Два бюджета, две цены и две модели очереди. В каждом варианте отдельный счёт.",
            (paper.get("through_ns") or 0) / 10**9, 180,
            phase=None if following else "ожидает проверки записи", tone="ok" if following else "scheduled",
            paused_for_disk=(sport_capture.get("state") == "disk_guard" and following
                             and paper.get("last_segment") == paper_health.get("last_segment")
                             and sport_capture.get("sealed_segments") is not None
                             and paper.get("coverage", {}).get("segments") == sport_capture["sealed_segments"]),
        )
    comparison = DATA / "archive_compare"
    available = read(comparison / "availability.json")
    if available:
        needed = available.get("required_hours", [])
        missing = available.get("missing_hours", [])
        completed = sum((comparison / f"2026-11-30T{hour}.json").is_file() for hour in needed)
        job = "c11-november"
        worker = read(comparison / "compare-status.json")
        stamp = modified(comparison / "compare-status.json")
        busy = (processes.get(job) and worker.get("stage") in {"reading_archive", "comparing_local"}
                and 0 <= now - stamp <= 300 and not missing)
        finished = bool(needed) and completed == len(needed)
        phase, tone = "ждёт публикации архива", "scheduled"
        detail = "Часы в ожидании (UTC) — " + ", ".join(missing)
        if finished:
            phase, tone = "сверка завершена", "finished"
            detail = f"Готово часовых отчётов — {completed}."
        elif busy:
            phase, tone = "сверяет данные", "ok"
            detail = f"Сейчас {worker.get('hour')} UTC. Архивных запросов — {n(worker.get('requests'))}."
        elif not missing:
            phase, detail = "ожидает обработки", "Проверка продолжится с первого незакрытого часа."
        add(
            "3.7", "Сверка архива с записью Mac", job,
            f"Доступно часов — {len(needed) - len(missing)} из {len(needed)} · сверено — {completed}",
            detail, stamp or modified(comparison / "availability.json"), phase=phase, tone=tone,
        )
    return dict(
        checked=local(now),
        running=sum(bool(processes.get(k)) for k in tracked),
        total=len(tracked),
        items=items,
        dated_quota=dated_quota_status(DATA),
        shared_disk=shared_disk_sample(),
        hourly_pool_available=(DATA / "rewards/hourly_pool_share/hourly.csv").is_file(),
        journal=JOURNAL,
        journal_entries=journal_entries(),
        coordinator=panel_feed.build(
            data=DATA,
            journal=JOURNAL_FILES.parent,
            now=datetime.fromtimestamp(now, UTC),
        ),
    )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in (f"localhost:{PORT}", f"{HOST}:{PORT}"):
            self.send_error(403)
            return
        path = self.path.split("?", 1)[0]
        if path == "/":
            data = (HERE / "status.html").read_bytes()
            mime = "text/html"
        elif path == "/owner-plan":
            try:
                data = owner_page.render()
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                self.send_error(503)
                return
            mime = "text/html"
        elif path == "/reward-pool-hourly.csv":
            try:
                data = (DATA / "rewards/hourly_pool_share/hourly.csv").read_bytes()
            except FileNotFoundError:
                self.send_error(404)
                return
            mime = "text/csv"
        elif path in ("/status.json", "/codex-status.json"):
            try:
                data = json.dumps(
                    snapshot() if path == "/status.json" else panel_feed.build(),
                    ensure_ascii=False,
                    allow_nan=False,
                ).encode()
            except (OSError, ValueError, subprocess.SubprocessError):
                self.send_error(503)
                return
            mime = "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def arm():
    domain = f"gui/{os.getuid()}"
    if (
        subprocess.run(
            ["/bin/launchctl", "print", domain + "/" + LABEL], capture_output=True
        ).returncode
        == 0
    ):
        return
    home = DATA / "status"
    home.mkdir(parents=True, exist_ok=True)
    job = home / "status.plist"
    config = dict(
        Label=LABEL,
        ProgramArguments=[sys.executable, "-m", "latency.status", "serve"],
        WorkingDirectory=str(HERE.parent),
        RunAtLoad=True,
        KeepAlive=True,
        ThrottleInterval=30,
        StandardErrorPath=str(home / "server.err"),
    )
    job.write_bytes(plistlib.dumps(config))
    subprocess.run(["/bin/launchctl", "bootstrap", domain, str(job)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", nargs="?", default="show", choices=["show", "serve", "arm"]
    )
    cmd = parser.parse_args().command
    if cmd == "serve":
        from latency.panel_publish import periodic

        with ThreadingHTTPServer((HOST, PORT), Handler) as server:
            Thread(target=periodic, name="coordinator-feed", daemon=True).start()
            server.serve_forever()
    elif cmd == "arm":
        arm()
    else:
        info = snapshot()
        print(
            f"{info['checked']} · Белград · служб с PID {info['running']}/{info['total']}"
        )
        for r in info["items"]:
            print(
                f"{r['plan']:10s} {r['name']} · {r['state']} · {r['numbers']} · {r['proc']} · {r['last']}"
            )
