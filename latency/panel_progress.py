"""Local evidence for coordinator assignments. Never reads raw tapes or contacts a service."""

from contextlib import closing
from functools import lru_cache
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3
import time

from latency.dated_records import MACRO_GUARD_SAFETY_SECONDS
from latency.dated_records.quota import status as dated_quota_status
from latency.forward_paper.ticket_closure import heartbeat_leads
from latency.market_capture import PRE_MS, POST_MS
from latency.tape_sweep import fetch as macro_schedule

TAKEN, ACTIVE, WAITING, DONE = "взята", "идёт", "ждёт данных", "сдана"
KEYS = """interim final full-tapes second-table rewards lead3-rerun season stale stop-tickets causal-full
panel-2122 macro macro-employment macro-fomc macro-cpi release-maps source-census source-recording forward-recording archive-compare retention
nhl-recording nhl-replay external-btc independent-audit nonus-audit lead3-archive disk receipt
signal-buyers signal-audit signal-prize signal-participants rewards-quoter round1-fade
paper-no-temperature paper-extreme-mid pool-share-hourly dated-precip dated-lists dated-quota
precip-settlement-source annual-side-books postgame-paper
paper-competition-age archive-basketball-depth archive-weather-depth reward-rates-and-score venue-score-14""".split()
LIMIT = 256 * 1024


def read(path, default=None):
    try:
        with path.open("rb") as f:
            raw = f.read(LIMIT + 1)
        if len(raw) <= LIMIT:
            return json.loads(raw)
    except (OSError, ValueError):
        pass
    return {} if default is None else default


def utc(value, unit=1):
    if not value:
        return None
    try:
        if isinstance(value, str) and not value.replace(".", "", 1).isdigit():
            t = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if t.tzinfo is None:
                return None
        else:
            t = datetime.fromtimestamp(float(value) / unit, UTC)
        return t.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def modified(path):
    try:
        return utc(path.stat().st_mtime)
    except (AttributeError, OSError):
        return None


def spotify_horizon(coverage, catalog=None):
    second = 10**9
    if catalog and catalog.get("stage") == "enumerated":
        counts = (catalog.get("counts") or {}).get("spotify_wrapped") or {}
        total = counts.get("markets")
        as_of = utc(catalog.get("catalog_observed_ms"), 1000)
        if (as_of and isinstance(total, int) and total > 0 and counts.get("closed") == total
                and counts.get("recordable") == 0 and counts.get("retained_unseen") == 0):
            at = datetime.fromisoformat(as_of).strftime("%d.%m %H:%M:%S UTC")
            return (f"Spotify. По каталогу на {at} закрыты все контракты ({num(total)} из {num(total)}). "
                    "Период наблюдения за их стаканами до расчёта закончился.")
    cutoff = coverage.get("sealed_through_ns")
    if not isinstance(cutoff, int) or not utc(cutoff, second):
        return "Для Spotify пока нет подтверждённого среза непрерывной записи."
    at = datetime.fromtimestamp(cutoff // second, UTC).strftime("%d.%m %H:%M:%S")
    prefix = f"Spotify, срез {at} UTC."
    if not 0 <= time.time() - cutoff / second <= 30 * 60:
        return prefix + " Свежих данных для расчёта 48 часов пока нет."
    if coverage.get("state") == "gap":
        return prefix + " В записи зафиксирован разрыв. Рубеж 48 часов можно определить после восстановления книг."
    if coverage.get("state") != "ok":
        return prefix + " Свежих данных для расчёта 48 часов пока нет."
    groups = coverage.get("groups") or {}
    pauses = sorted(
        (int(release - macro_schedule.BEFORE - MACRO_GUARD_SAFETY_SECONDS),
         int(release + macro_schedule.AFTER))
        for release in macro_schedule.RELEASES
        if (release + macro_schedule.AFTER) * second >= cutoff
    )

    def date(seconds):
        return datetime.fromtimestamp(seconds, UTC).strftime("%d.%m %H:%M:%S UTC")

    horizons = []
    blocked = False
    for key, label in (("headline", "Основные рынки"), ("side", "Дополнительные рынки")):
        group = groups.get(key) or {}
        valid, registered = group.get("valid"), group.get("registered")
        target = group.get("all_48h_ns")
        counts = f"{label} ({num(valid)} из {num(registered)} с книгой YES и прямым наблюдением NO)"
        if not valid or not isinstance(target, int) or not utc(target, second):
            message = "срок неизвестен"
        elif target <= cutoff:
            message = "все наблюдаемые пары уже набрали 48 часов"
        elif pauses and pauses[0][0] * second <= target:
            blocked = True
            first = group.get("first_48h_ns", target if valid == 1 else None)
            if isinstance(first, int) and first <= cutoff:
                message = "часть пар уже набрала 48 часов, для всех времени до паузы не хватит"
            elif isinstance(first, int) and first < pauses[0][0] * second:
                message = "до паузы 48 часов может набрать только часть пар"
            elif isinstance(first, int):
                message = "ни одна пара не успеет набрать 48 часов до паузы"
            else:
                message = "для всех пар времени до паузы не хватит"
        else:
            # Round up only for display; compare exact nanoseconds above.
            message = date((target + second - 1) // second)
        horizons.append(f"{counts} — {message}.")
    if blocked:
        start, end = pauses[0]
        # A new pair can only arrive strictly after the inclusive end. A second
        # scheduled hold within the next 48 hours resets that lower bound again.
        earliest = end + 48 * 3600
        for next_start, next_end in pauses[1:]:
            if next_start > earliest:
                break
            earliest = max(earliest, next_end + 48 * 3600)
        horizons.append(
            f"Плановая пауза записи с {date(start)} до {date(end)} включительно. "
            f"После нового приёма обеих сторон следующие непрерывные 48 часов "
            f"могут завершиться только после {date(earliest)}."
        )
    return " ".join([prefix, "Рубеж 48 часов при непрерывной записи.", *horizons])


def select(db, sql, args=()):
    try:
        with closing(
            sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.025)
        ) as con:
            return con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []


def num(v):
    return f"{int(v):,}".replace(",", " ") if isinstance(v, (int, float)) else "—"


def item(counter="Наблюдений пока нет", at=None, state=TAKEN, expected=None):
    result = {"counter": counter, "last_data_utc": at, "state": state}
    if expected:
        result["expected"] = expected
    return result


def running(stage, stamp, minutes=45):
    if stage in (
        "refused",
        "protected",
        "halted",
        "failed",
        "needs_review",
        "disk_guard",
        "disk_pause",
        "rate_limited",
        "protected_macro_window",
        "disk",
        "stopped",
        "waiting",
        "error",
        "incomplete",
        "completed",
        "finished",
    ):
        return WAITING
    if not stage or not stamp:
        return TAKEN
    age = time.time() - datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    return ACTIVE if -30 <= age <= minutes * 60 else WAITING


def mtime_or_none(file):
    return modified(file) if file.is_file() else None


def two_day_replay_counts(root):
    days = sum((root / "days" / f"2026-08-{d}.json").is_file() for d in (18, 19))
    hours = sum(
        1
        for date in ("2026-08-18", "2026-08-19")
        for _ in (root / "hours" / date).glob("????-??-??T??.json")
    )
    return f"Готово суток — {days}/2 · сохранено часовых квитанций — {hours}"


@lru_cache(maxsize=4)
def tagged_replay_hours(path, size, mtime_ns):
    # Size and modification time identify the version published by the replay worker.
    try:
        with path.open("rb") as f:
            coverage = json.load(f)["coverage"]
        if isinstance(coverage, list):
            return frozenset(
                (row["family"], row["hour"]) for row in coverage if row["score_sha256"]
            )
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def season_selection_counts(folder, scope):
    exhaustive = scope == "all_archive_trades"
    source = folder / ("all-trades/selection.json" if exhaustive else "selection.json")
    families = read(source).get("families", {})
    label = (
        "Прочитано для отбора по всем архивным категориям"
        if exhaustive else "Прочитано для отбора по меткам"
    )
    results = folder / "results.json"
    try:
        st = results.stat()
        replayed = tagged_replay_hours(results, st.st_size, st.st_mtime_ns)
    except OSError:
        replayed = None
    counts = []
    repeats = []
    for key, name in (("lol", "LoL"), ("mlb", "MLB")):
        row = families.get(key, {})
        counts.append(
            f"{name} {num(row.get('hours_read'))}/{num(row.get('hours_expected'))} ч"
        )
        done = (
            sum(family == key for family, _hour in replayed)
            if replayed is not None else None
        )
        repeats.append(f"{name} {num(done)}/8 ч")
    selection = " · ".join([label, *counts])
    preliminary = " · ".join(["Проверено часов из предварительного отбора по меткам", *repeats])
    return f"{selection}. {preliminary}"


def apply_registry(result, data):
    registry = read(data.parent / "panel_assignments.json", [])
    if not isinstance(registry, list):
        return
    journal = data.parent.parent.with_name("polymarket-lab-journal-codex") / "journal"
    open_keys = {r.get("progress_key") for r in registry if not r.get("submitted_utc")}
    for row in registry:
        key = row.get("progress_key")
        if key == "receipt" or key not in result or key in open_keys:
            continue
        name = row.get("submission_file")
        stamp = utc(row.get("submitted_utc"))
        if (
            stamp
            and isinstance(name, str)
            and Path(name).name == name
            and (journal / name).is_file()
        ):
            status = result[key]
            status["state"] = DONE
            status["expected"] = "Сдача опубликована в журнале"
            if row.get("counter"):
                status["counter"] = row["counter"]
            if not status["last_data_utc"]:
                status["last_data_utc"] = stamp


@lru_cache(maxsize=4)
def uncapped_families(path, size, mtime_ns):
    # Read the final counts once per immutable output. No large JSON is parsed per browser poll.
    if size > 3_000_000:
        return None
    try:
        with path.open("rb") as file:
            doc = json.load(file)
        return (len(doc["families_passing"]), len(doc["families"]))
    except (OSError, KeyError, ValueError, TypeError):
        return None


def tape_progress(data, result):
    tape = data / "tape_sweep"
    manifest = read(data.parent / "tape_sweep/interim_manifest.json").get(
        "metadata", {}
    )
    if manifest:
        result["interim"] = item(
            f"{num(manifest.get('markets'))} рынков · {num(manifest.get('rows_retained'))} строк",
            utc(manifest.get("calculated_utc")),
            WAITING,
        )
    frozen = read(tape / "analysis/out/summary.json")
    if frozen:
        passes = frozen.get("families_passing", [])
        result["final"] = item(
            f"{len(passes)} из {num(frozen.get('families'))} семейств прошли · {num(frozen.get('markets_used'))} рынков",
            mtime_or_none(tape / "analysis/out/summary.json"),
            WAITING,
        )
    f = tape / "full-store-summary.json"
    full = read(f)
    meta = dict(
        select(
            tape / "full.sqlite",
            "SELECT key,value FROM meta WHERE key IN ('phase','posthoc','completed_at')",
        )
    )
    if full:
        receipt = utc(meta.get("completed_at") or full.get("completed_at")) or modified(
            f
        )
        result["full-tapes"] = item(
            f"{num(full.get('verified_markets'))}/{num(full.get('markets'))} рынков · {num(full.get('verified_rows'))} строк",
            receipt,
            WAITING
            if meta.get("phase", full.get("phase")) == "complete"
            or full.get("shared_stop")
            else running(full.get("phase"), receipt),
        )
    phase = meta.get("posthoc") or full.get("posthoc")
    stage = tape / "analysis_uncapped"
    seal = read(stage / "complete.json")
    if seal.get("finished_utc"):
        artifact = data.parent / "tape_sweep/families_uncapped.json"
        summary = "таблица готова"
        if artifact.is_file():
            st = artifact.stat()
            verdict = uncapped_families(artifact, st.st_size, st.st_mtime_ns)
            if verdict:
                summary = f"{verdict[0]}/{verdict[1]} семейств прошли"
        result["second-table"] = item(
            f"{num(full.get('verified_rows'))} строк в повторном расчёте · {summary}",
            utc(seal["finished_utc"]),
            WAITING,
        )
    elif phase == "running":
        when = max(
            filter(
                None,
                (
                    mtime_or_none(stage / x)
                    for x in ("s3_events.log", "s4_report.log", "s5_tables.log")
                ),
            ),
            default=None,
        )
        result["second-table"] = item(
            f"Расчёт по {num(full.get('verified_rows'))} строкам", when, ACTIVE
        )
    elif full:
        result["second-table"] = item(
            f"Полные ленты {num(full.get('verified_markets'))}/{num(full.get('markets'))} рынков",
            result["full-tapes"]["last_data_utc"],
            WAITING,
        )
    causal = read(tape / "causal-r150/status.json")
    if causal:
        t = utc(causal.get("at"))
        result["causal-full"] = item(
            f"{num(causal.get('markets'))} рынков · {num(causal.get('events'))} событий",
            t,
            WAITING
            if causal.get("phase") == "published"
            else running(causal.get("phase"), t),
        )


def research_progress(data, result):
    fade = read(data / "round1_fade/status.json")
    if fade:
        stamp = utc(fade.get("updated_utc"))
        state = fade.get("stage")
        count = f"Обработано часов — {num(fade.get('processed_hours'))}/1 048 · пропущено — {num(fade.get('skipped_hours'))}"
        if fade.get("current_hour"):
            count += f" · текущий час UTC {fade['current_hour']}"
        if state == "archive_download" and fade.get("object_size"):
            count += f" · файл — {num(fade.get('object_bytes'))} из {num(fade['object_size'])} байт"
        phase = (
            WAITING
            if state in {"waiting_for_catalog", "local_stop", "complete"}
            else running(state, stamp, 15)
        )
        result["round1-fade"] = item(count, stamp, phase)
    r = data / "rewards"
    plan = read(r / "campaign.json")
    worker = read(r / "status.json")
    if plan and worker:
        last = worker.get("last", {})
        tick = worker.get("last_processed_minute")
        slots = (
            0
            if tick is None
            else max(0, min(tick + 1, plan["end_minute"]) - plan["start_minute"])
        )
        t = utc(last.get("last_response_ms") or last.get("finished_ms"), 1000)
        if t is None and tick is not None:
            # The last slot can be a documented release pause. Never advance the data clock for a skipped slot.
            trade = read(r / "trades/status.json")
            end = trade.get("end_minute_exclusive")
            if end and trade.get("state") == "caught_up":
                t = utc(end * 60)
        result["rewards"] = item(
            f"{slots}/1440 завершённых интервалов · два стакана у {num(last.get('both_books'))}/{num(last.get('eligible'))} рынков",
            t,
            running(worker.get("state"), t, 4),
        )
    paper = read(r / "quoter/status.json")
    if paper:
        stamp = utc(paper.get("updated_ms"), 1000)
        result["rewards-quoter"] = item(
            f"Минут с решением — {num(paper.get('decisions'))} · рынков в корзине — {num(paper.get('roster'))} · "
            f"минут бумажного учёта — {num(paper.get('accounted'))}",
            stamp,
            WAITING if paper.get("reason") == "missing_recent_book" else running(paper.get("state"), stamp, 4),
        )
    for code, key in (("B", "paper-no-temperature"), ("V", "paper-extreme-mid")):
        folder = r / "quoter/variants" / code
        current = read(folder / "status.json")
        if current:
            stamp = utc(current.get("updated_ms"), 1000)
            armed = current.get("state") == "armed"
            result[key] = item(
                f"Рынков в корзине — {num(current.get('roster'))} · минут с решением — {num(current.get('decisions'))} · "
                f"минут бумажного учёта — {num(current.get('accounted'))}",
                stamp,
                WAITING if armed or current.get("reason") == "missing_recent_book" else running(current.get("state"), stamp, 4),
            )
    series = read(r / "hourly_pool_share/status.json")
    if series:
        stamp = utc(series.get("updated_utc") or series.get("as_of_utc"))
        result["pool-share-hourly"] = item(
            f"Рынков в закреплённом списке — {num(series.get('cohort_count'))} · "
            f"закрытых часовых интервалов — {num(series.get('hours_complete'))}",
            stamp,
            running(series.get("stage"), stamp, 80),
        )
    lead = data / "lead3-archive"
    revised = lead / "semantic-2051"
    w = read(revised / "status.json")
    if w:
        t = utc(w.get("checked_utc"))
        result["lead3-rerun"] = item(
            f"{two_day_replay_counts(revised)} · рынков — {num(w.get('markets'))} · "
            f"получено байт за текущий запуск — {num(w.get('bytes'))}",
            t,
            running(w.get("stage"), t),
            "После независимого повтора 18 и 19 августа",
        )
    stopped = read(lead / "reconciled-stop.json")
    w = read(lead / "status.json")
    if stopped or w:
        result["lead3-archive"] = item(
            f"{len(list((lead / 'days').glob('????-??-??.json')))} суточных результатов",
            utc(w.get("checked_ms"), 1000),
            WAITING
            if stopped
            else running(w.get("stage"), utc(w.get("checked_ms"), 1000)),
        )
    b = data / "book_gate/part-b"
    w = read(b / "status.json")
    if w:
        count = season_selection_counts(b, w.get("scope"))
        t = utc(w.get("updated_utc"))
        result["season"] = item(
            f"{count} · {num(w.get('bytes'))} байт",
            t,
            running(w.get("stage"), t),
            "После отбора восьми часов каждого вида и повтора стаканов",
        )
    a = data / "archive_compare"
    w = read(a / "stale/scan-status.json")
    if w:
        h = w.get("hour", "—")
        t = utc(w.get("updated"))
        result["stale"] = item(
            f"Архив {h} UTC · групп {num(w.get('row_group'))}/{num(w.get('groups'))} · {num(w.get('fetched_bytes'))} байт",
            t,
            running(w.get("state"), t),
        )
    av = read(a / "availability.json")
    if av:
        needed = set(av.get("required_hours", []))
        present = set(av.get("published_hours", []))
        worker = read(a / "compare-status.json")
        hours_done = sum((a / f"2026-11-30T{hour}.json").is_file() for hour in needed)
        stamp = utc(worker.get("updated_utc"))
        state = WAITING
        counter = f"Доступно {len(needed & present)} из {len(needed)} часов. Сверено {hours_done}."
        expectation = "После публикации нужных архивных часов"
        if worker.get("stage") in {"reading_archive", "comparing_local"} and not (needed - present):
            state = running("recording", stamp, 5)
            counter += f" Текущий час — {worker.get('hour')} UTC."
            expectation = "После сверки четырёх часов и публикации итога в журнале"
        elif needed and hours_done == len(needed):
            expectation = "Часовые сравнения готовы, итог передаётся в журнал"
        result["archive-compare"] = item(counter, stamp or utc(av.get("checked_utc")), state, expectation)
    paper = read(data / "forward-paper/status.json")
    if paper:
        feeds = paper.get("feeds", {})
        t = utc(feeds.get("market"), 1000)
        result["forward-recording"] = item(
            f"{num(paper.get('subscribed'))} токенов · {num(paper.get('counters', {}).get('market'))} кадров рынка",
            t,
            running(paper.get("state"), t, 3),
        )
        closed = heartbeat_leads(paper, data / "forward-paper/decisions.sqlite")
        if closed:
            change = read(data / "forward-paper/2037z-handover-before.json")
            result["stop-tickets"] = item(
                "Билеты закрыты для правил " + ", ".join(map(str, closed)),
                utc(paper.get("started") or change.get("checked_ms"), 1000),
                WAITING,
            )
    disk = select(
        data / "disk-observations.sqlite",
        "SELECT ns,allocated,free FROM observations ORDER BY ns DESC LIMIT 1",
    )
    if disk:
        ns, allocated, free = disk[0]
        t = utc(ns, 10**9)
        result["disk"] = item(
            f"Данные {allocated / 1e9:.2f} ГБ из 50 ГБ · свободно на томе {free / 1e9:.1f} ГБ",
            t,
            running("recording", t, 35),
        )


def earlier_progress(data, result):
    repo = data.parent
    calendar = read(repo / "calendar.json")
    now = utc(time.time())
    upcoming = sorted(
        (utc(e.get("at")), e.get("id"))
        for e in calendar.get("events", [])
        if e.get("sides") == ["market"] and utc(e.get("at")) and utc(e["at"]) > now
    )
    if upcoming:
        result["macro"] = item(
            f"Предстоит окон по календарю {len(upcoming)}",
            None,
            WAITING,
        )
    for event in calendar.get("events", []):
        key = "macro-" + str(event.get("id"))
        at = utc(event.get("at"))
        if key not in result or event.get("sides") != ["market"] or not at:
            continue
        release = datetime.fromisoformat(at).timestamp()
        current = time.time()
        folder = data / event["id"]
        if current < release - PRE_MS / 1000:
            result[key] = item(f"Ожидает релиза {at}", state=WAITING)
        elif current < release + POST_MS / 1000:
            # Inspect metadata only. Each release owns its own attempts.
            stamps = [modified(path) for path in folder.glob("attempt-*/market.jsonl")]
            stamp = max(filter(None, stamps), default=None)
            if stamp and 0 <= current - datetime.fromisoformat(stamp).timestamp() < 30:
                result[key] = item("Обновляется файл записи этого релиза", stamp, ACTIVE)
            else:
                result[key] = item("Окно открыто, свежая запись пока не подтверждена", stamp, WAITING)
        else:
            stamp = mtime_or_none(folder / "result.json")
            text = "Замер записан, ожидает отчёта" if stamp else "Окно закончилось, ожидает результата записи"
            result[key] = item(text, stamp, WAITING)
    maps = [p for p in (repo / "mapping").glob("*.json")]
    if maps:
        inspected = [read(p).get("inspected_utc") for p in maps]
        result["release-maps"] = item(
            f"{len(maps)} карт релизов",
            max(filter(None, (utc(d) for d in inspected)), default=None),
            WAITING,
        )
    for key, relative, measure in [
        ("source-census", "sources/census.md", "Перепись источников сохранена"),
        ("independent-audit", "mapping/audit.md", "Сверка корзин по четырём картам"),
        (
            "nonus-audit",
            "audits/macro_nonus_race.md",
            "Проверка релизов за пределами США сохранена",
        ),
    ]:
        p = repo / relative
        if p.is_file():
            result[key] = item(measure, None, WAITING)
    sources = data / "sources"
    worker = read(sources / "worker-status.json")
    if worker:
        since = worker.get("at")
        folder = sources / str(since)
        latest = mtime_or_none(folder / "book.jsonl.gz")
        if not latest:
            # The source worker writes its timestamp immediately before creating a segment.
            # One directory level, without reading any live or historical tape.
            last = max(
                (p for p in sources.iterdir() if p.name.isdigit()),
                key=lambda x: x.name,
                default=None,
            )
            latest = mtime_or_none(last / "book.jsonl.gz") if last else None
        families = worker.get("families")
        family_count = len(families) if isinstance(families, dict) else None
        counter = f"{num(worker.get('markets'))} рынков · {num(family_count)} семейств"
        if worker.get("state") == "disk_guard":
            counter = "Запись на паузе по диску. Число доступных рынков неизвестно."
        result["source-recording"] = item(
            counter,
            latest,
            running(worker.get("state"), latest, 15),
        )
    legacy = data / "c4-legacy"
    w = read(legacy / "status.json")
    runtime = w.get("runtime")
    if (
        isinstance(runtime, str)
        and len(runtime) == 64
        and all(ch in "0123456789abcdef" for ch in runtime)
    ):
        folder = legacy / "runs" / runtime
        p = max(folder.glob("*/status.json"), key=lambda f: f.parent.name, default=None)
        active = read(p) if p else {}
        if active:
            t = utc(active.get("updated_ns"), 10**9)
            result["external-btc"] = item(
                f"{num(w.get('resolved_windows'))} проверенных окон BTC · {num(active.get('ws_events', {}).get('last_trade_price'))} сделок текущей записи",
                t,
                running(w.get("phase"), t, 5),
            )
    nhl = read(data / "nhl/status.json")
    if nhl:
        result["nhl-recording"] = item(
            f"{num(nhl.get('frames'))} сообщений · {num(nhl.get('qualifying_scheduled'))} зачётных игр",
            utc(nhl.get("last_score_ms") or nhl.get("checked_ms"), 1000),
            WAITING if nhl.get("no_new_entries") else ACTIVE,
        )
    nhl = read(data / "book_gate/hours/closed.json")
    if nhl:
        result["nhl-replay"] = item(
            f"{num(nhl.get('events'))} сигналов · {num(nhl.get('filled'))} бумажных исполнений",
            utc(nhl.get("closed_at")),
            WAITING,
        )
    ret = read(data / "forward-paper/retention-1811z-hour.json")
    if ret:
        dates = ret.get("raw_utc_half_open") or []
        result["retention"] = item(
            f"{num(ret.get('minutes_present'))}/{num(ret.get('minutes_expected'))} минут проверены · {num(ret.get('compressed_bytes'))} байт",
            utc(dates[-1]) if dates else None,
            WAITING,
        )
    panel = read(data / "status/journal-read.json")
    if panel:
        result["panel-2122"] = item(
            "Чтение журнала зафиксировано", utc(panel.get("last_read_utc")), TAKEN
        )


def signal_progress(data, result):
    tape = data / "tape_sweep"
    result["signal-participants"] = item(
        "Ожидается выбор десяти семейств", None, WAITING
    )
    for key in ("signal-buyers", "signal-prize", "signal-participants"):
        state = read(tape / key / "status.json")
        if not state:
            continue
        at = utc(state.get("at") or state.get("updated_utc"))
        if key == "signal-buyers":
            count = f"Обработано рынков — {num(state.get('completed'))}"
            if state.get("markets") is not None:
                count += f"/{num(state['markets'])}"
            count += f" · событий — {num(state.get('events'))}"
        elif key == "signal-participants":
            count = (
                f"Проверено семейств — {num(state.get('families_done'))}/10"
                f" · рынков — {num(state.get('markets'))}/{num(state.get('markets_total'))}"
                f" · покупок — {num(state.get('attributed_prints'))}"
            )
        else:
            count = f"Оценено событий — {num(state.get('events_scored'))}/{num(state.get('events_total'))} · семейств — {num(state.get('families_done'))}/82"
        stage = state.get("phase")
        if stage in {"published", "complete"}:
            result[key] = item(
                count, at, ACTIVE, "Расчёт готов. Идёт проверка перед передачей Фейблу."
            )
        else:
            result[key] = item(
                count,
                at,
                WAITING if stage == "waiting_for_events" else running(stage, at),
            )
    log = tape / "signal-audit-run.log"
    try:
        with log.open("rb") as f:
            lines = f.read(LIMIT).splitlines()
    except FileNotFoundError:
        lines = []
    if lines:
        families = set()
        for line in lines:
            family, _, value = line.partition(b" ")
            if value.startswith(b"{"):
                try:
                    row = json.loads(value)
                except (ValueError, UnicodeError):
                    continue
                if isinstance(row, dict) and "protocol" in row and "rows" in row:
                    families.add(family)
        at = modified(log)
        result["signal-audit"] = item(
            f"Пересчитано семейств — {len(families)}/10", at, running("checking", at)
        )


def dated_progress(data, result):
    quota = dated_quota_status(data)
    size = quota["allocated_bytes"]
    if size is None:
        count = "Занятое место пока неизвестно"
    else:
        count = f"Физически занято {num(size)} из {num(quota['quota_bytes'])} байт · {100 * size / quota['quota_bytes']:.1f}%"
    first = quota["first_at_or_above"]
    if first:
        count += f" · первое наблюдение на уровне 80% или выше — {first['observed_utc']}"
    result["dated-quota"] = item(count, quota["observed_utc"], WAITING if size is None else ACTIVE)
    folder = data / "dated-records"
    recorder = read(folder / "recorder/status.json")
    iem = read(folder / "iem/status.json")
    for study, key in (("RND2-02", "dated-lists"), ("RND2-04", "dated-precip")):
        group = recorder.get("by_study", {}).get(study, {})
        if not group and not (study == "RND2-04" and iem):
            continue
        known = group.get("seeded_markets")
        counter = (
            f"Рынков с исходным стаканом — {num(known)} из {num(group.get('markets'))}"
            f" · сообщений о сделках WS — {num(group.get('trades'))}"
        )
        if isinstance(group.get("two_sided_markets"), int):
            counter += f" · с ценами покупки и продажи — {num(group['two_sided_markets'])}"
        stamp = utc(group.get("last_data_utc"))
        live_books = (
            bool(known) and recorder.get("state") == "streaming"
            and running("recording", utc(recorder.get("updated_utc")), 3) == ACTIVE
        )
        active = live_books
        if study == "RND2-04":
            products = iem.get("november_products")
            if isinstance(products, int):
                counter += f" · ноябрьских продуктов IEM — {num(products)}"
            else:
                counter += " · ждём первый отчёт IEM"
            poll = utc(iem.get("last_poll_utc"))
            if poll:
                stamp = max(filter(None, [stamp, poll]))
                active = active or (
                    iem.get("state") in {"observing", "polling"}
                    and running("recording", poll, 15) == ACTIVE
                )
        result[key] = item(counter, stamp, ACTIVE if active else WAITING)

    settlement = read(folder / "precipitation-review.json")
    if settlement:
        stamp = utc(settlement.get("as_of_utc"))
        counter = (
            f"Правил корзин — {num(settlement.get('rule_markets'))}"
            f" · подтверждён диапазон — {num(settlement.get('closed_winning_ladders'))}"
            f" из {num(settlement.get('observed_ladders'))} городов"
            f" · точная цифра расчёта — у {num(settlement.get('exact_values_confirmed'))}"
        )
        if settlement.get("conflicts"):
            counter += f" · противоречий — {num(settlement['conflicts'])}"
        for city, counts in (settlement.get("bucket_outcomes") or {}).items():
            yes, no = counts["yes"], counts["no"]
            if yes or no or counts["earlier_only"]:
                counter += f" · {city} — итог у {num(yes + no)} из {num(counts['total'])} корзин (YES {num(yes)}, NO {num(no)})"
                if counts["earlier_only"]:
                    counter += f", ранее подтверждено ещё {num(counts['earlier_only'])}"
        source_state = result["dated-precip"]["state"]
        cities = settlement.get("observed_ladders")
        exact = settlement.get("exact_values_confirmed")
        if (isinstance(cities, int) and cities > 0
                and settlement.get("closed_winning_ladders") == cities
                and isinstance(exact, int) and 0 <= exact < cities
                and settlement.get("conflicts") == 0):
            source_state = WAITING
        result["precip-settlement-source"] = item(counter, stamp, source_state)

    annual = read(folder / "annual-review.json")
    if annual:
        stamp = utc(annual.get("sealed_through_ns"), 10**9)
        counter = (
            f"Проверено окон после сделок кандидатов — {num(annual.get('windows_observed'))}"
            f" · подтверждённых победителей главных рынков — {num(annual.get('winner_tokens_confirmed'))}"
        )
        if annual.get("last_candidate_side_markets") is not None:
            counter += (
                f" · в последнем окне все 10 минут видны у {num(annual.get('last_candidate_full_600s'))}"
                f" из {num(annual['last_candidate_side_markets'])} боковых рынков"
            )
        horizon = spotify_horizon(
            read(folder / "spotify-continuity.json"), read(folder / "catalog-status.json")
        )
        result["annual-side-books"] = item(counter, stamp, result["dated-lists"]["state"], horizon)


def postgame_progress(data, result):
    folder = data / "postgame"
    capture = read(folder / "capture-status.json")
    summary = read(folder / "paper-status.json")
    health = read(folder / "paper-health.json")
    if not capture:
        return
    stamp = utc(capture.get("last_data_ns"), 10**9)
    state = running("recording", stamp, 2) if capture.get("state") == "streaming" else WAITING
    first = summary.get("coverage", {}).get("first_book_ns") or capture.get("first_book_ns")
    expected = "Недельная сводка после " + utc(first + 7 * 86400 * 10**9, 10**9) if first else None
    cells = summary.get("cells", {})
    cell = cells.get("5000|0.995|conservative", {})
    counter = f"Стаканы обеих сторон — {num(capture.get('seeded_markets'))} из {num(capture.get('active_markets'))} рынков. "
    if health.get("state") == "error" or not summary.get("last_segment"):
        counter += "Бумажный расчёт ждёт проверки сегмента."
        state = WAITING if health.get("state") == "error" else state
    else:
        replay_stamp = utc(summary.get("through_ns"), 10**9)
        if state == ACTIVE and running("recording", replay_stamp, 3) != ACTIVE:
            state = WAITING
        counter += (f"Сигналов — {num(summary.get('signals'))}. Счёт $5 000 по 0,995 "
                    f"без отмен в очереди — {num(cell.get('orders'))} заявок, "
                    f"{num(cell.get('filled_orders'))} с известным исполнением. "
                    f"Из них рассчитано — {num(cell.get('settled_filled'))}, "
                    f"с подтверждённым убытком — {num(cell.get('losses'))}. "
                    f"Объём исполнения неизвестен полностью или частично у {num(cell.get('uncertain'))} заявок.")
        conservative = cells.get("5000|0.990|conservative", {}).get("filled_orders")
        estimated = cells.get("5000|0.990|estimated_cancels", {}).get("filled_orders")
        if conservative is not None and estimated is not None:
            counter += (" По 0,990 заявок с модельным исполнением без поправки на отмены — "
                        f"{num(conservative)}, с поправкой — {num(estimated)}.")
        small_skips = cells.get("1000|0.995|conservative", {}).get("skips")
        large_skips = cell.get("skips")
        if isinstance(small_skips, dict) and isinstance(large_skips, dict):
            counter += (" Пропуски из-за нехватки свободных средств по 0,995 без отмен — "
                        f"{num(small_skips.get('capital', 0))} при $1 000 и "
                        f"{num(large_skips.get('capital', 0))} при $5 000.")
    result["postgame-paper"] = item(counter, stamp, state, expected)


def progress(data: Path) -> dict[str, dict]:
    """Read only bounded summaries, filenames and small indexed SQLite lookups."""
    data = Path(data).resolve()
    result = {key: item() for key in KEYS}
    tape_progress(data, result)
    research_progress(data, result)
    earlier_progress(data, result)
    signal_progress(data, result)
    dated_progress(data, result)
    postgame_progress(data, result)
    for key, protocol, detail in (
        ("reward-rates-and-score", "paper_rate_check_protocol.md", "Зафиксированы четыре рынка и пять групп возраста для сверки первого окна А"),
        ("venue-score-14", "venue_score_protocol.md", "Сверяются 14 рынков с известным временем чтения биржевого показателя"),
    ):
        path = data.parent / "rewards" / protocol
        if path.is_file():
            stamp = modified(path)
            result[key] = item(detail, stamp, running("reading", stamp))
    dates = read(data / "rewards/creation/progress.json")
    if dates:
        count = f"Даты создания · {num(dates.get('markets_dated'))} рынков"
        if dates.get("minutes_done") is not None:
            count += f" · проверено {num(dates['minutes_done'])}/{num(dates.get('minutes_needed'))} минут"
        elif dates.get("markets_needed") is not None:
            count += f" из {num(dates['markets_needed'])}"
        stamp = utc(dates.get("updated_utc"))
        result["paper-competition-age"] = item(count, stamp, running(dates.get("phase"), stamp))
    spec = data.parent / "archive_compare/extra_windows.json"
    if spec.is_file():
        transfer = read(data / "archive_compare/extra_progress.json")
        stamp = utc(transfer.get("updated_utc")) or modified(spec)
        count = "Окно Mac закреплено для сверки с архивом"
        if transfer.get("requests"):
            count += f" · прочитано из архива по двум рынкам {num(transfer.get('bytes'))} байт"
        for key in ("archive-basketball-depth", "archive-weather-depth"):
            result[key] = item(count, stamp, running(transfer.get("stage", "reading"), stamp))
    apply_registry(result, data)
    return result
