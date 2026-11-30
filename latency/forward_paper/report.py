"""Incremental paper coverage, official settlements and one immutable daily journal message."""

import asyncio
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import time
from urllib.parse import quote
import zlib

from latency.run import JOURNAL, publish_files
from latency.clock_quality import ClockSeries, sample_if_due
from latency.forward_paper.minute_io import minute_files, minute_id, read_minute
from latency.sources.watcher import PROTECTED

DAY = 86400000
GAMMA = "https://gamma-api.polymarket.com"
FAST = {b"market", b"binance", b"other_binance"}
TYPE = re.compile(rb'^\{"type":"([^"]+)"')
EXPECTED = {1: 0.41, 2: 0.69, 3: 0.27}


def stamp():
    return time.time_ns() // 1000000


def protected():
    return any(lo - 120 <= time.time() < hi + 3 for lo, hi in PROTECTED)


def database(data):
    db = sqlite3.connect(data / "reports.sqlite", timeout=8)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS raw_files(name TEXT PRIMARY KEY, minute INTEGER, bytes INTEGER, counts TEXT, err TEXT);
        CREATE TABLE IF NOT EXISTS markets(cid TEXT PRIMARY KEY, slug TEXT, event TEXT, lead INTEGER, tokens TEXT,
            end_ms INTEGER, next_poll INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0, outcome TEXT, ref TEXT);
        CREATE TABLE IF NOT EXISTS deliveries(day TEXT PRIMARY KEY, name TEXT, body TEXT, pushed INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS outcome_queue(id TEXT PRIMARY KEY, body TEXT);
        CREATE TABLE IF NOT EXISTS cursors(name TEXT PRIMARY KEY, seq INTEGER);
        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, td INTEGER, lead INTEGER,
            status TEXT, cid TEXT, token TEXT, shares REAL, cost REAL, fee REAL);
        CREATE INDEX IF NOT EXISTS record_td ON records(td);
    """)
    # Rows created before formal activation belong exclusively to the preliminary run.
    if "period" not in {r[1] for r in db.execute("PRAGMA table_info(records)")}:
        db.execute(
            "ALTER TABLE records ADD COLUMN period TEXT NOT NULL DEFAULT 'preliminary'"
        )
    db.execute("CREATE INDEX IF NOT EXISTS record_period_td ON records(period,td)")
    if "execution_ms" not in {r[1] for r in db.execute("PRAGMA table_info(records)")}:
        db.execute("ALTER TABLE records ADD COLUMN execution_ms INTEGER")
        db.execute("DELETE FROM cursors WHERE name='engine'")
    return db


def track(db, cid, slug, event, lead, tokens, end):
    if cid and slug and event and isinstance(tokens, dict) and len(tokens) == 2 and end:
        db.execute(
            "INSERT OR IGNORE INTO markets(cid,slug,event,lead,tokens,end_ms) VALUES(?,?,?,?,?,?)",
            (cid, slug, event, lead, json.dumps(tokens), int(end)),
        )


def index_record(db, r):
    if (
        r.get("lane", "paper") != "paper"
        or not r.get("id")
        or r.get("lead") not in (1, 2, 3)
    ):
        return
    if r.get("type") not in ("decision", "gap", "paper_observation"):
        return
    db.execute(
        """INSERT INTO records(id,td,lead,status,cid,token,shares,cost,fee,period,execution_ms)
        VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET execution_ms=excluded.execution_ms
        WHERE records.execution_ms IS NULL AND excluded.execution_ms IS NOT NULL""",
        (
            r["id"],
            r["t_d"],
            r["lead"],
            r.get("status") or r["type"],
            r["market"],
            r.get("token"),
            float(r.get("shares") or 0),
            float(r.get("cost_usd") or 0),
            float(r.get("fee_usd") or 0),
            r.get("study_period", "preliminary"),
            r.get("execution_ms"),
        ),
    )
    if r.get("status") == "filled" or r["lead"] == 1:
        track(
            db,
            r["market"],
            r.get("slug"),
            r.get("event_slug"),
            r["lead"],
            r.get("tokens"),
            r.get("end_ms"),
        )


def engine_index(data, db):
    path = data / "decisions.sqlite"
    if not path.exists():
        return
    source = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    try:
        if not source.execute(
            "SELECT 1 FROM sqlite_master WHERE name='paper_records'"
        ).fetchone():
            return
        cursor = db.execute("SELECT seq FROM cursors WHERE name='engine'").fetchone()
        for seq, body in source.execute(
            "SELECT rowid,body FROM paper_records WHERE rowid>? ORDER BY rowid LIMIT 5000",
            (cursor[0] if cursor else 0,),
        ):
            index_record(db, json.loads(zlib.decompress(body)))
            db.execute("INSERT OR REPLACE INTO cursors VALUES('engine',?)", (seq,))
    finally:
        source.close()


def raw_index(data, db, now, limit=10):
    indexed = dict(db.execute("SELECT name,bytes FROM raw_files"))
    n = 0
    for path in minute_files(data / "raw"):
        minute, _ = minute_id(path)
        size = path.stat().st_size
        if minute >= now // 60000 - 1 or indexed.get(path.name) == size:
            continue
        if n >= limit or protected():
            break
        counts = Counter()
        err = None
        if not db.in_transaction:
            db.execute("BEGIN")
        db.execute("SAVEPOINT archive_minute")
        try:
            with read_minute(path) as lines:
                for line in lines:
                    match = TYPE.match(line)
                    typ = match[1] if match else b""
                    if typ in FAST:
                        counts[typ.decode()] += 1
                        continue
                    row = json.loads(line)
                    kind = row["type"]
                    counts[kind] += 1
                    if kind == "universe" and row.get("lead") == 1:
                        for m in row["markets"]:
                            track(
                                db,
                                m["condition_id"],
                                m["slug"],
                                m["event"],
                                1,
                                m["tokens"],
                                m["end_ms"],
                            )
                    if kind == "second":
                        counts["timer_close"] += row.get("closed_by") == "timer"
                    if kind == "gap" and row.get("lane", "paper") == "paper":
                        counts["gap_ms_sum"] += max(0, row["end_ms"] - row["start_ms"])
                    if (
                        kind in ("decision", "gap", "paper_observation")
                        and "t_d" in row
                    ):
                        index_record(db, row)
        except (EOFError, OSError, ValueError, KeyError) as exc:
            db.execute("ROLLBACK TO archive_minute")
            counts.clear()
            err = type(exc).__name__
        except BaseException:
            db.execute("ROLLBACK TO archive_minute")
            raise
        finally:
            db.execute("RELEASE archive_minute")
        db.execute(
            "INSERT OR REPLACE INTO raw_files VALUES(?,?,?,?,?)",
            (path.name, minute, size, json.dumps(counts), err),
        )
        n += 1


def array(value):
    return json.loads(value) if isinstance(value, str) else value


def official(market, requested, known_at):
    cid, slug, _, lead, raw_tokens, _ = requested
    if (
        not market
        or market.get("slug") != slug
        or market.get("conditionId") != cid
        or market.get("closed") is not True
    ):
        return
    if market.get("umaResolutionStatus") not in (None, "", "resolved"):
        return
    names, ids, prices = (
        array(market.get(k)) for k in ("outcomes", "clobTokenIds", "outcomePrices")
    )
    if not all(
        isinstance(x, list) and len(x) == 2 for x in (names, ids, prices)
    ) or dict(zip(names, ids)) != json.loads(raw_tokens):
        return
    values = [Decimal(str(v)) for v in prices]
    if sorted(values) != [0, 1]:
        return
    # Closing trading can precede resolution. The timestamp below is an observed
    # upper bound unless Gamma provides an explicit resolution timestamp.
    resolved = known_at
    basis = "first_observed_resolved"
    when = market.get("resolvedTime")
    if when:
        dt = datetime.fromisoformat(when.replace("Z", "+00:00"))
        if dt.utcoffset() is not None and 0 <= int(dt.timestamp() * 1000) <= known_at:
            resolved = int(dt.timestamp() * 1000)
            basis = "gamma_resolvedTime"
    return {
        "type": "outcome",
        "id": f"outcome/{cid}",
        "market": cid,
        "lead": lead,
        "winner_token": ids[values.index(1)],
        "known_at_ms": known_at,
        "resolved_ms": resolved,
        "ts_ms": known_at,
        "resolution_time_basis": basis,
        "source": "Gamma market outcomePrices",
        "closedTime": market.get("closedTime"),
    }


def reference(event, slug):
    if not isinstance(event, dict) or event.get("slug") != slug:
        return
    md = event.get("eventMetadata") or {}
    if any(k not in md or md[k] is None for k in ("priceToBeat", "finalPrice")):
        return
    a, b = (Decimal(str(md[k])) for k in ("priceToBeat", "finalPrice"))
    if a.is_finite() and b.is_finite() and min(a, b) > 0:
        return {"priceToBeat": str(a), "finalPrice": str(b)}


def flush_outcomes(db, emit):
    for rid, body in db.execute(
        "SELECT id,body FROM outcome_queue ORDER BY rowid"
    ).fetchall():
        emit(json.loads(body))
        with db:
            db.execute("DELETE FROM outcome_queue WHERE id=?", (rid,))


def next_outcome(db, fetch, emit, now):
    row = db.execute(
        """SELECT cid,slug,event,lead,tokens,end_ms,outcome FROM markets WHERE end_ms<=? AND
        next_poll<=? AND (outcome IS NULL OR (lead=1 AND ref IS NULL)) ORDER BY next_poll,end_ms LIMIT 1""",
        (now, now),
    ).fetchone()
    if not row:
        return False
    cid, slug, event, lead, tokens, end, old = row
    try:
        response = fetch(GAMMA + "/markets/slug/" + quote(slug, safe=""))
        observed = stamp()
        result = json.loads(old) if old else official(response, row[:6], observed)
        ref = None
        if result and lead == 1:
            for ev in (response or {}).get("events", []):
                ref = reference(ev, event)
                if ref:
                    break
            if not ref and not protected():
                time.sleep(2.05)
                if not protected():
                    try:
                        ref = reference(
                            fetch(GAMMA + "/events/slug/" + quote(event, safe="")),
                            event,
                        )
                    except (OSError, ValueError, ArithmeticError, RuntimeError):
                        # A missing secondary reference must not discard a verified terminal price.
                        ref = None
        note = dict(result, **(ref or {})) if result else None
        envelope = None
        if note and not old:
            envelope = note
        elif ref:
            envelope = dict(
                type="btc_reference",
                id="reference/" + cid,
                lead=1,
                market=cid,
                ts_ms=stamp(),
                **ref,
            )
        if envelope:
            db.execute(
                "INSERT OR IGNORE INTO outcome_queue VALUES(?,?)",
                (envelope["id"], json.dumps(envelope)),
            )
        db.execute(
            """UPDATE markets SET outcome=COALESCE(outcome,?),ref=COALESCE(ref,?),attempts=attempts+1,
            next_poll=?+MIN(86400000,300000*(1 << MIN(attempts,8))) WHERE cid=?""",
            (
                json.dumps(note) if note else None,
                json.dumps(ref) if ref else None,
                now,
                cid,
            ),
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        RuntimeError,
    ) as exc:
        db.execute(
            "UPDATE markets SET attempts=attempts+1,next_poll=? WHERE cid=?",
            (now + 3600000, cid),
        )
        emit(
            dict(
                type="outcome_read_error",
                market=cid,
                ts_ms=stamp(),
                reason=type(exc).__name__,
            )
        )
    # Commit verification and the exact outcome timestamp together before delivery.
    db.commit()
    flush_outcomes(db, emit)
    return True


def utc_day(t):
    return datetime.fromtimestamp(t / 1000, timezone.utc).date().isoformat()


def daily_text(db, start, now, clock=None):
    if clock is None:
        clock = ClockSeries.read(start, start + DAY + 60000)
    day = utc_day(start)
    minutes = list(
        db.execute(
            "SELECT minute,counts,err FROM raw_files WHERE minute>=? AND minute<?",
            (start // 60000, start // 60000 + 1440),
        )
    )
    coverage = Counter()
    for _, raw, err in minutes:
        if not err:
            coverage.update(json.loads(raw))
    complete = {m for m, c, err in minutes if not err}
    damaged = {m for m, c, err in minutes if err}
    restarts = db.execute(
        "SELECT COALESCE(SUM(json_extract(counts,'$.startup')),0) FROM raw_files WHERE minute<? AND err IS NULL",
        (start // 60000,),
    ).fetchone()[0]
    starts = coverage["startup"]
    n_restart = max(0, starts - (0 if restarts else 1))
    late_share = (
        f"{coverage['binance_late'] / coverage['binance']:.1%}"
        if coverage["binance"]
        else "нет сделок"
    )
    lines = [
        "от: Codex · кому: Claude · нужно: к сведению",
        "",
        f"## Пункты 5.2 и 5.3, бумажная торговля за {day} UTC",
        "",
        f"Данные прочитаны из неповреждённых файлов за {len(complete - damaged)} из 1 440 минут. Минут с повреждённым окончанием {len(damaged)}. Перезапусков {n_restart}, зарегистрированных разрывов {coverage['gap']}, отключений {coverage['disconnect']}. Интервалы разрывов в разных потоках могут совпадать. Сумма длительностей {coverage['gap_ms_sum'] / 1000:.3f} с.",
        f"Получено кадров рынка {coverage['market']}, сделок BTCUSDT {coverage['binance']}, поздних сделок {coverage['binance_late']} ({late_share}), закрытий секунд таймером {coverage['timer_close']} из {coverage['second']}. Опросов стакана {coverage['poll']}, пропусков ответа по отдельному рынку {coverage['missing_poll_book']}, ошибок опроса {coverage['poll_error']}, ошибок поиска рынков {coverage['discovery_error']}.",
        "",
    ]
    lines.append(clock.summary(start, start + DAY))
    periods = [
        r[0]
        for r in db.execute(
            "SELECT DISTINCT period FROM records WHERE td<? ORDER BY period",
            (start + DAY,),
        )
    ] or ["preliminary"]
    for period in periods:
        title = (
            "Предварительная запись"
            if period == "preliminary"
            else f"Формальная серия {period}"
        )
        lines.extend(
            [
                "",
                f"### {title}",
                "",
                "| Зацепка | Сигналы | Исполнено | Упущено / ниже минимума | Цена / стакан вне условий | Исход известен / открыт | Проигрыши | Стоимость входов / комиссии, $ | Итог по известным, $ | Исторический ориентир для известных, $ |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        cumulative = []
        timing_notes = []
        for lead in (1, 2, 3):
            status = Counter(
                dict(
                    db.execute(
                        "SELECT status,count(*) FROM records WHERE lead=? AND period=? AND td>=? AND td<? GROUP BY status",
                        (lead, period, start, start + DAY),
                    )
                )
            )
            costs = fees = gain = all_gain = 0.0
            known = loss = all_known = all_open = 0
            quality = Counter()
            clean_known = 0
            clean_pnl = 0.0
            for td, token, shares, cost, fee, executed, outcome in db.execute(
                """SELECT r.td,r.token,r.shares,r.cost,r.fee,r.execution_ms,m.outcome FROM records r
                    LEFT JOIN markets m ON r.cid=m.cid WHERE r.lead=? AND r.period=? AND r.td<? AND r.status='filled'""",
                (lead, period, start + DAY),
            ):
                same_day = td >= start
                if same_day:
                    costs += cost
                    fees += fee
                    timing = clock.classify(td, executed)
                    quality[timing] += 1
                outcome = json.loads(outcome) if outcome else None
                if not outcome or outcome["known_at_ms"] > now:
                    all_open += 1
                    continue
                won = token == outcome["winner_token"]
                pnl = shares * won - cost
                all_gain += pnl
                all_known += 1
                if same_day:
                    gain += pnl
                    known += 1
                    loss += not won
                    if timing == "within":
                        clean_pnl += pnl
                        clean_known += 1
            signals = (
                status["filled"]
                + status["missed"]
                + status["below_min"]
                + status["unmeasured"]
            )
            lines.append(
                f"| {lead} | {signals} | {status['filled']} | {status['missed']} / {status['below_min']} | {status['not_by_price']} / {status['not_by_book']} | {known} / {status['filled'] - known} | {loss} | {costs:.2f} / {fees:.2f} | {gain:.2f} | {known * EXPECTED[lead]:.2f} |"
            )
            cumulative.append(
                f"{lead} — {all_gain:+.2f} $ по {all_known}, ожидают исхода {all_open}"
            )
            timing_notes.append(
                f"Зацепка {lead}: в пределах 20 мс {quality['within']}, превышение {quality['over']}, "
                f"без достаточного замера {quality['unknown']}. По известным исходам все {known} дали {gain:+.2f} $, "
                f"из них с подтверждёнными часами {clean_known} дали {clean_pnl:+.2f} $."
            )
        lines.extend(
            [
                "",
                "С начала этой серии, по билетам до конца суток с известным к составлению сводки исходом: "
                + "; ".join(cumulative)
                + ".",
                "",
                *timing_notes,
            ]
        )
    refs = db.execute(
        "SELECT count(*),count(ref),count(outcome) FROM markets WHERE lead=1 AND end_ms>=? AND end_ms<?",
        (start, start + DAY),
    ).fetchone()
    lines += [
        "",
        "Стоимость включает комиссию. Итог складывается по официально разрешённым бумажным билетам. Ориентиры из версии 1.3 составляют 0,41 / 0,69 / 0,27 USD на исполнение соответственно. Для BTC это верхний ориентир исторического аналога.",
        f"Окна BTC, попавшие в учёт: {refs[0]}. Разрешение подтверждено у {refs[2]}, обе официальные цены зафиксированы у {refs[1]}.",
        (
            "Кандидат в день 0 пока не установлен."
            if all(p == "preliminary" for p in periods)
            else "Формальные серии помечены зарегистрированной датой начала."
        )
        + " Минуты с данными показывают присутствие записи. Предварительные сделки в формальный результат не входят.",
    ]
    return "\n".join(lines) + "\n"


def publish_previous(data, db, now):
    first = db.execute("SELECT min(minute) FROM raw_files").fetchone()[0]
    if first is None:
        return
    today = (now // DAY) * DAY
    for start in range((first * 60000 // DAY) * DAY, today, DAY):
        day = utc_day(start)
        prev = db.execute(
            "SELECT name,body,pushed FROM deliveries WHERE day=?", (day,)
        ).fetchone()
        if prev and prev[2]:
            continue
        # Finish indexing known files before freezing this one-time report.
        files = {
            p.name: p.stat().st_size
            for p in minute_files(data / "raw")
            if start <= minute_id(p)[0] * 60000 < start + DAY
        }
        indexed = dict(
            db.execute(
                "SELECT name,bytes FROM raw_files WHERE minute>=? AND minute<?",
                (start // 60000, start // 60000 + 1440),
            )
        )
        if files != indexed:
            return
        if not prev:
            name = (
                datetime.fromtimestamp(now / 1000, timezone.utc).strftime(
                    "%Y%m%d-%H%MZ"
                )
                + f"-codex-claude-forward-paper-{day}.md"
            )
            content = daily_text(db, start, now)
            db.execute("INSERT INTO deliveries VALUES(?,?,?,0)", (day, name, content))
            db.commit()
        else:
            name, content, _ = prev
        file = JOURNAL / "journal" / name
        if file.exists() and file.read_text() != content:
            raise ValueError("conflicting immutable journal file")
        if not file.exists():
            file.write_text(content)
        publish_files(
            JOURNAL, "journal", [file], f"journal: forward paper results for {day}"
        )
        db.execute("UPDATE deliveries SET pushed=1 WHERE day=?", (day,))
        db.commit()
        return


def cycle(data, fetch, emit):
    if protected():
        return
    now = stamp()
    db = database(data)
    try:
        sample_if_due()
        flush_outcomes(db, emit)
        with db:
            engine_index(data, db)
            raw_index(data, db, now)
        if not protected():
            publish_previous(data, db, now)
        # One market per request round, no more than three markets per minute. No
        # finance or trading endpoints or double queries on the same unresolved row.
        for i in range(3):
            if protected() or (data / "gamma-api.polymarket.com.refused").exists():
                break
            with db:
                if not next_outcome(db, fetch, emit, stamp()):
                    break
            if i < 2:
                time.sleep(2.1)
    finally:
        db.close()


async def report_loop(data, fetch, emit):
    while True:
        try:
            await asyncio.to_thread(cycle, Path(data), fetch, emit)
        except (
            OSError,
            sqlite3.Error,
            RuntimeError,
            ValueError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
        ) as exc:
            emit(
                {
                    "type": "paper_report_error",
                    "reason": type(exc).__name__,
                    "ts_ms": stamp(),
                }
            )
        await asyncio.sleep(60)
