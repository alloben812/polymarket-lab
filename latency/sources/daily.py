"""Reduce completed chunks and publish one dated report after each UTC observation day."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import random
import statistics
import time

from latency.sources import analyze, first_reaction
from latency.sources.watcher import DATA, END, PROTECTED, ROOT, persist
from latency.run import JOURNAL, publish_files

ALL_FAMILIES = {
    "nba",
    "nhl",
    "nfl",
    "cfb",
    "cbb",
    "football",
    "mma",
    "cricket",
    "f1",
    "golf",
    "tennis",
    "cs2",
    "lol",
    "dota2",
    "val",
    "crypto-strike",
    "crypto-updown-15m",
    "crypto-updown-1h",
    "crypto-updown-4h",
    "weather",
    "macro-nonus",
    "politics",
    "culture",
    "tech-ai",
    "finance",
    "mentions",
    "tweet-count",
}


def backfill_reactions(folder, obj):
    # Previously sealed reductions remain byte-for-byte intact. Extinct raw files
    # leave an explicit unknown in daily(); there is no inference from trade counts.
    facts = obj.get("facts", [])
    raw = folder / "book.jsonl.gz"
    target = DATA / "first_reaction" / (folder.name + ".json")
    if (
        obj.get("first_reaction_version")
        or not facts
        or target.exists()
        or not raw.exists()
    ):
        return
    digest = obj.get("files", {}).get(raw.name)
    manifest = (folder / "manifest.json").read_bytes()
    if not digest or hashlib.sha256(manifest).hexdigest() != obj.get("manifest_sha256"):
        return
    with raw.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
            return
    markets = analyze.market_bindings(json.loads(manifest))
    tape = analyze.reaction_tape(markets, facts)
    for row in analyze.read_feed(raw):
        tape.accept(row)
    measured = first_reaction.reductions(markets, facts, tape, obj["end"])
    target.parent.mkdir(exist_ok=True)
    persist(
        target,
        dict(
            first_reaction_version=1,
            manifest_sha256=obj["manifest_sha256"],
            book_sha256=digest,
            rows=[[*key, value] for key, value in sorted(measured.items())],
        ),
    )


def reduce_all():
    dest = DATA / "reduced"
    dest.mkdir(exist_ok=True)
    for d in sorted(DATA.iterdir()):
        if not d.name.isdecimal() or not (d / "done.json").exists():
            continue
        target = dest / (d.name + ".json")
        if not target.exists():
            obj = analyze.reduce_chunk(d)
            obj["files"] = {}
            for p in d.glob("*.jsonl.gz"):
                with p.open("rb") as f:
                    obj["files"][p.name] = hashlib.file_digest(f, "sha256").hexdigest()
            obj["manifest_sha256"] = hashlib.sha256(
                (d / "manifest.json").read_bytes()
            ).hexdigest()
            persist(target, obj)
        else:
            obj = json.loads(target.read_text())
            backfill_reactions(d, obj)
            if "source_counters_status" not in obj and "source_activity" not in obj:
                # The original reduced format discarded source status before raw deletion.
                obj["source_counters_status"] = "unavailable_in_legacy_reduction"
                persist(target, obj)


def spread(values):
    if not values:
        return "—"
    med = statistics.median(values)
    q = (
        statistics.quantiles(values, n=4, method="inclusive")
        if len(values) > 1
        else [med] * 3
    )
    return f"{med:.2f} [{q[0]:.2f}, {q[2]:.2f}]"


def bootstrap(values):
    rng = random.Random(20261130)
    draws = sorted(
        statistics.median(rng.choices(values, k=len(values))) for _ in range(2000)
    )
    return draws[49], draws[1949]


def event_values(rows, getter):
    by_event = defaultdict(lambda: defaultdict(list))
    for r in rows:
        value = getter(r)
        if value is not None:
            by_event[r["event"]][r.get("moment", r["key"])].append(value)
    return [
        statistics.median(statistics.median(v) for v in moments.values())
        for moments in by_event.values()
    ]


def depth_pair(rows, field):
    return " / ".join(
        spread(event_values(rows, lambda r: r.get(f"old_{field}_at_{when}")))
        for when in ("receipt", "arrival")
    )


def cash_summary(rows, budget):
    def metric(r, key):
        fill = (r.get("paper") or {}).get(budget)
        if fill is None:
            return None
        if key == "upside":
            return fill["shares"] - fill["cost"] - fill["fee"]
        return fill[key]

    return " / ".join(
        spread(event_values(rows, lambda r: metric(r, key)))
        for key in ("shares", "cost", "fee", "upside")
    )


def table_row(out, cells):
    out.append("| " + " | ".join(str(x).replace("|", "&#124;") for x in cells) + " |")


def counts_text(counts):
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "—"


def bounded_summary(rows):
    verified = []
    for r in rows:
        tested = r.get("bounded_timing") or {}
        interval = tested.get("lag_bounds_ms")
        if (
            tested.get("quality") == "verified"
            and r.get("source_timing") == "binance_clock_bracket"
            and r.get("source") == "Binance Spot closed 1m candle"
            and r.get("final") is True
            and isinstance(interval, list)
            and len(interval) == 2
            and all(type(v) is int for v in interval)
            and interval[0] <= interval[1]
        ):
            verified.append(r)
    # Unweighted events are the units sampled by bootstrap. For both bounds the
    # same rows, event order and seeded draws are used.
    ends = [
        event_values(verified, lambda r: r["bounded_timing"]["lag_bounds_ms"][i])
        for i in (0, 1)
    ]
    moments = len({(r["event"], r.get("moment", r["key"])) for r in verified})
    events = len(ends[0])
    cells = [len(rows), f"{moments} / {events}", spread(ends[0]), spread(ends[1])]
    if moments < 30 or events < 5:
        return [*cells, "—", "—", "мало данных"]
    low_ci, high_ci = [bootstrap(values) for values in ends]
    if low_ci[1] < 0 and high_ci[1] < 0:
        verdict = "Mac получил источник раньше движения"
    elif low_ci[0] > 0 and high_ci[0] > 0:
        verdict = "Mac получил источник позже движения"
    else:
        verdict = "порядок не установлен"
    return [*cells, *(f"[{lo:.2f}, {hi:.2f}]" for lo, hi in (low_ci, high_ci)), verdict]


def daily(day):
    groups = defaultdict(list)
    active_families = set()
    active_groups = set()
    seen = set()
    coverage = defaultdict(Counter)
    reasons = defaultdict(Counter)
    chunks = legacy = 0
    candle_history = {}
    for path in sorted((DATA / "reduced").glob("*.json")):
        chunk = json.loads(path.read_text())

        def fmt(ts):
            return datetime.fromtimestamp(ts / 1000, timezone.utc).date().isoformat()

        if fmt(chunk["start"]) <= day <= fmt(chunk["end"]):
            chunks += 1
            active_families.update(chunk["families"])
            active_groups.update(tuple(x) for x in chunk.get("source_groups", []))
            if chunk.get("source_activity") is None:
                legacy += 1
            else:
                for kind in chunk.get("source_kinds", []):
                    coverage[kind]
                for kind, a in chunk["source_activity"].get(day, {}).items():
                    coverage[kind].update(a["counts"])
                    reasons[kind].update(a["reasons"])
        supplements = {}
        if (
            fmt(chunk["start"]) <= day <= fmt(chunk["end"])
            and not chunk.get("first_reaction_version")
            and chunk["facts"]
        ):
            add = DATA / "first_reaction" / path.name
            if add.is_file():
                sidecar = json.loads(add.read_text())
                if sidecar["manifest_sha256"] == chunk.get(
                    "manifest_sha256"
                ) and sidecar["book_sha256"] == chunk.get("files", {}).get(
                    "book.jsonl.gz"
                ):
                    supplements = {tuple(r[:3]): r[3] for r in sidecar["rows"]}
        for row in chunk["facts"]:
            evidence = supplements.get(first_reaction.fact_id(row))
            if evidence is not None:
                row = {**row, "first_reaction": evidence}
            date = fmt(row["received_ms"])
            key = (row["condition_id"], row["source"], row["key"])
            if date <= day and row["source"] == "Binance Spot closed 1m candle":
                candle_history.setdefault(key, row)
            if date != day:
                continue
            if key not in seen:
                seen.add(key)
                groups[(row["family"], row["source"], row["independent"])].append(row)

    out = [
        f"# Сторона источника и сторона рынка · {day} UTC",
        "",
        f"Интервалов записи с покрытием части суток — {chunks}. Старых интервалов без сохранённых счётчиков источника — {legacy}.",
        "В скобках приведены квартили по событиям. Положительный лаг означает, что Mac получил сигнал после изменения цены. Бутстреп описывает разброс наблюдений по событиям. Для вывода об опережении нужны проверенные границы неопределённости времени источника.",
        "",
        "| Семейство | Источник | События / моменты / строки | Моментов с измеренным лагом | Источник минус рынок, мс | Наблюдение | Причины и статусы строк |",
        "|---|---|---:|---:|---|---|---|",
    ]
    active_groups.update(groups)
    represented = {g[0] for g in active_groups}
    for family in sorted((ALL_FAMILIES | active_families) - represented):
        table_row(
            out, [family, "—", "0 / 0 / 0", 0, "—", "без зарегистрированной пары", "—"]
        )

    money = []
    for family, source, independent in sorted(active_groups):
        rows = groups[(family, source, independent)]
        label = source + (
            " · независимый" if independent else " · ретрансляция площадки"
        )
        timed = [
            r
            for r in rows
            if r["quality"] == "observed"
            and type(r["source_ms"]) is int
            and r["lag_ms"] is not None
        ]
        values = event_values(timed, lambda r: r["lag_ms"])

        def moments(items):
            return len({(r["event"], r.get("moment", r["key"])) for r in items})

        n = moments(timed)
        verdict = "мало данных"
        if n >= 30 and len(values) >= 5:
            lo, hi = bootstrap(values)
            # Event bootstrap does not bound publication time or the choice of first
            # market movement under a coarse source clock.
            verdict = (
                f"описательный, точность не проверена (95% ДИ [{lo:.2f}, {hi:.2f}])"
            )
        quality = Counter(r["quality"] for r in rows)
        quality.update(
            "timing_" + r["bounded_timing"]["quality"]
            for r in rows
            if "bounded_timing" in r
        )
        quality.update(r["clock_pair_error"] for r in rows if r.get("clock_pair_error"))
        quality.update(
            "missing_" + x for r in rows for x in r.get("missing_inputs", [])
        )
        table_row(
            out,
            [
                family,
                label,
                f"{len({r['event'] for r in rows})} / {moments(rows)} / {len(rows)}",
                n,
                spread(values),
                verdict,
                counts_text(quality),
            ],
        )
        if not rows:
            continue

        for name, field in (
            ("до метки источника", None),
            ("при последнем старом показании", "previous_reading_diagnostic"),
            ("непосредственно до получения", "receipt_baseline_diagnostic"),
        ):
            # Each table row uses one source, one reference and one set of moments.
            # Keep missing baselines in each eligible diagnostic denominator.
            if field is None:
                sample = rows
            else:
                uncertain = [
                    r
                    for r in rows
                    if r["quality"] == "source_clock_missing_or_outside_60s"
                ]
                if not uncertain:
                    continue
                sample = [
                    {**r, **dict.fromkeys(analyze.DEPTH_FIELDS), **(r.get(field) or {})}
                    for r in uncertain
                ]
            zero = sum(r.get("old_usd_at_receipt") == 0 for r in sample)
            unknown = sum(r.get("old_usd_at_receipt") is None for r in sample)
            possible = sum(r.get("paper") is not None for r in sample)
            poll = spread(event_values(sample, lambda r: r.get("poll_interval_ms")))
            money.append(
                [
                    family,
                    label,
                    name,
                    len(sample),
                    poll,
                    depth_pair(sample, "shares"),
                    depth_pair(sample, "usd"),
                    f"{zero} / {unknown}",
                    f"{possible}/{len(sample)}",
                    cash_summary(sample, "20"),
                    cash_summary(sample, "50"),
                ]
            )

    out.extend(
        [
            "",
            "## Стакан и две бумажные покупки",
            "",
            "Для показаний без метки публикации приведены две отдельные точки отсчёта. Колонка лага выше использует только измерения с меткой источника.",
            "Для каждого бюджета значения идут в порядке: акции / стоимость / комиссия / верхняя граница результата при выигрыше токена. Сценарии рассчитаны по непрерывно доступному объёму; реализованная прибыль неизвестна.",
            "",
            "| Семейство | Источник | База цены | Строк | Интервал показаний, мс | Акции при получении / прибытии | Доллары при получении / прибытии | Нулевой / неизвестный объём при получении | Известное исполнение / всего строк | Бюджет $20 | Бюджет $50 |",
            "|---|---|---|---:|---|---|---|---|---|---|---|",
        ]
    )
    for cells in money:
        table_row(out, cells)

    out.extend(
        [
            "",
            "## Состояние источников",
            "",
            "| Канал | Сообщения | Причины пропусков и отказов |",
            "|---|---|---|",
        ]
    )
    for kind in sorted(coverage):
        table_row(out, [kind, counts_text(coverage[kind]), counts_text(reasons[kind])])
    if candle_history:
        out.extend(
            [
                "",
                "## Закрытия минутных свечей Binance с проверенными границами времени",
                "",
                "Расчёт использует пары с одним и тем же исходным стаканом и первым движением для всего интервала времени закрытия. Лаг измерен между двумя моментами получения на Mac с погрешностью округления ±1 мс. Квартили и 95% бутстреп-интервалы рассчитаны по событиям.",
                "",
                "| Период UTC | Всего строк | Проверенные моменты / события | Нижняя граница лага, мс | Верхняя граница, мс | 95% ДИ нижней | 95% ДИ верхней | Порядок получения |",
                "|---|---:|---:|---|---|---|---|---|",
            ]
        )
        history = list(candle_history.values())
        today = [r for r in history if fmt(r["received_ms"]) == day]
        for label, sample in ((day, today), (f"С начала записи по {day}", history)):
            table_row(out, [label, *bounded_summary(sample)])
    out.extend(
        first_reaction.markdown(
            [r for rows in groups.values() for r in rows], active_groups
        )
    )
    return "\n".join(out) + "\n"


def deliver(day):
    dest = ROOT / "latency/sources/reports"
    dest.mkdir(exist_ok=True)
    p = dest / (day + ".md")
    text = daily(day)
    p.write_text(text)
    publish_files(
        ROOT, "codex/release-race", [p], f"C-5 public source-market report for {day}"
    )
    marker = DATA / (day + ".published")
    now = datetime.now(timezone.utc)
    queued = DATA / (day + ".journal-name")
    if not queued.exists():
        queued.write_text(now.strftime("%Y%m%d-%H%MZ") + f"-codex-claude-c5-{day}.md")
    j = JOURNAL / "journal" / queued.read_text()
    if not j.exists():
        j.write_text("от: Codex · кому: Claude · нужно: к сведению\n\n" + text)
    publish_files(JOURNAL, "journal", [j], f"journal: C-5 observations for {day}")
    marker.touch()


def cycle():
    if any(a - 120 <= time.time() < b for a, b in PROTECTED):
        return
    reduce_all()
    day = datetime(2026, 11, 30, tzinfo=timezone.utc)
    # Allow the final chunk of the day to close before its UTC report.
    while day.timestamp() < END and day.timestamp() + 86400 + 1200 <= time.time():
        label = day.date().isoformat()
        if not (DATA / (label + ".published")).exists():
            deliver(label)
        day += timedelta(days=1)


def serve():
    import fcntl

    DATA.mkdir(exist_ok=True, parents=True)
    with (DATA / "reduce.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while time.time() < END + 86400:
            try:
                cycle()
            except Exception as e:
                persist(
                    DATA / "reduce-error.json",
                    {"at": time.time(), "type": type(e).__name__},
                )
            time.sleep(30)


if __name__ == "__main__":
    serve()
