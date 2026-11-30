"""Report coverage of archived rows. Unknown cells are never imputed as inactivity."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, UTC
import csv
import gzip
import json
import sys
from .stale_scan import DAYS, OUT, hours, read, utc


def empty_spans(mask, lo, hi):
    start = None
    for m in range(lo, hi + 1):
        absent = m < hi and not (mask & (1 << m))
        if absent and start is None:
            start = m
        if not absent and start is not None:
            yield (start, m)
            start = None


def between_observations(mask):
    if not mask:
        return []
    return list(empty_spans(mask, (mask & -mask).bit_length() - 1, mask.bit_length()))


def coverage_path(h, category):
    return OUT / "summaries" / h / (category + ".json")


def part_path(h, f):
    return OUT / "parts" / h / (f["file"] + ".coverage.gz")


def part(p):
    with gzip.open(p, "rt") as s:
        return json.load(s)


def merge_markets(parts):
    merged = {}
    for data in parts:
        for cid, (n, m, q, t) in data["markets"].items():
            row = merged.setdefault(cid, [0, 0, 0, 0])
            row[0] += n
            row[1] |= m
            row[2] |= q
            row[3] |= t
    return merged


def summarise(man, category, files):
    h = man["hour"]
    dest = coverage_path(h, category)
    if dest.is_file():
        return read(dest)
    pp = [part_path(h, f) for f in files]
    if not all(p.is_file() for p in pp):
        return None
    from latency.run import write_json

    parts = [part(p) for p in pp]
    if {p["sha256"] for p in parts} != {f["sha256"] for f in files}:
        raise ValueError("part fingerprint changed")
    allrows = merge_markets(parts)
    within = sum(x["inside"] for x in parts)
    total = sum(f["rows"] for f in files)
    minutes = 0
    with_hole = 0
    max_gap = 0
    sample = []
    for cid, (n, mask, q, t) in allrows.items():
        minutes |= mask
        missing = between_observations(mask)
        if missing:
            with_hole += 1
            gap = max(b - a for a, b in missing)
            if gap > max_gap:
                max_gap = gap
                sample = [cid]
            elif gap == max_gap and len(sample) < 3:
                sample.append(cid)
    targets = {}
    for p in parts:
        for cid, values in p["btc"].items():
            out = targets.setdefault(cid, [[0] * 3 for _ in range(5)])
            for a, b in zip(out, values, strict=True):
                for i in range(3):
                    a[i] += b[i]
    x = dict(
        hour=h,
        category=category,
        rows=total,
        inside=within,
        outside=total - within,
        markets=len(allrows),
        category_mask=minutes,
        bounded_holes=with_hole,
        longest_bounded_hole_minutes=max_gap,
        longest_examples=sample,
        btc=targets,
        parts=len(pp),
    )
    dest.parent.mkdir(exist_ok=True, parents=True)
    write_json(dest, x)
    return x


def classify_window(counts, known_open, complete):
    n = sum(sum(minute) for minute in counts)
    live = sum(any(minute) for minute in counts)
    return dict(
        rows=n,
        minutes_with_rows=live,
        empty_minutes=(5 - live if known_open and (complete or live == 5) else None),
        book_minutes=sum(minute[1] > 0 for minute in counts),
        trade_minutes=sum(minute[2] > 0 for minute in counts),
        independent_activity="unknown",
        per_minute=counts,
    )


def overview():
    catalogs = sorted((OUT / "manifests").glob("*.json"))
    cat = defaultdict(Counter)
    declared = defaultdict(lambda: defaultdict(int))
    recorded_hours = Counter()
    tracked = {d: Counter() for d in DAYS}
    windows = []
    examples = {}
    incomplete_gamma = []
    seen_parts = done_files = 0
    full_hours = 0
    outside = 0
    reported_through = []
    for path in catalogs:
        m = read(path)
        h = m["hour"]
        day = h[:10]
        bit = 1 << int(h[11:])
        recorded_hours[day] |= bit
        c = tracked[day]
        c["manifests"] += 1
        c["registered_windows"] += len(m["targets"])
        c["accepted_windows"] += sum(x["acceptance_known"] for x in m["targets"])
        c["identified_windows"] += sum(x["market"] is not None for x in m["targets"])
        incomplete_gamma.extend(
            (x["slug"], x["market"]) for x in m["targets"] if not x["acceptance_known"]
        )
        c["index_generation_differs"] += not m["matching_index_name"]
        by_category = defaultdict(list)
        for f in m["files"]:
            by_category[f["category"]].append(f)
        summaries = {}
        for name, files in by_category.items():
            declared[name][day] |= bit
            entry = cat[name]
            entry["declared_hours"] += 1
            entry["declared_rows"] += sum(f["rows"] for f in files)
            seen_parts += len(files)
            done_files += sum(part_path(h, f).is_file() for f in files)
            val = summarise(m, name, files)
            if val is None:
                continue
            summaries[name] = val
            outside += val["outside"]
            entry["finished_hours"] += 1
            entry["examined_rows"] += val["inside"]
            entry["category_empty_minutes"] += 60 - val["category_mask"].bit_count()
            entry["market_hours_with_gap"] += val["bounded_holes"]
            if val["longest_examples"] and val[
                "longest_bounded_hole_minutes"
            ] > examples.get(name, {}).get("minutes", 0):
                examples[name] = dict(
                    hour=h,
                    cid=val["longest_examples"][0],
                    minutes=val["longest_bounded_hole_minutes"],
                )
            entry["longest_bounded_hole_minutes"] = max(
                entry["longest_bounded_hole_minutes"],
                val["longest_bounded_hole_minutes"],
            )
        complete = len(summaries) == len(by_category)
        full_hours += complete
        if not summaries:
            continue
        if "crypto" in summaries:
            c["crypto_hours"] += 1
        if complete:
            c["all_categories"] += 1
        reported_through.append(h)
        for tgt in m["targets"]:
            if not tgt["market"]:
                continue
            cid = tgt["market"]["cid"][2:]
            minutes = [[0, 0, 0] for _ in range(5)]
            for v in summaries.values():
                match = v["btc"].get(cid)
                if match:
                    for a, b in zip(minutes, match, strict=True):
                        for i in range(3):
                            a[i] += b[i]
            x = classify_window(minutes, tgt["acceptance_known"], complete)
            crypto = summaries.get("crypto")
            crypto_empty = None
            if crypto is not None and tgt["acceptance_known"]:
                specific = crypto["btc"].get(cid, [[0, 0, 0] for _ in range(5)])
                crypto_empty = sum(not any(a) for a in specific)
            x.update(
                crypto_empty=crypto_empty,
                hour=h,
                slug=tgt["slug"],
                cid=cid,
                known_open=tgt["acceptance_known"],
                all_categories=complete,
                full_crypto="crypto" in summaries,
            )
            windows.append(x)
    undeclared = []
    for name, days in sorted(declared.items()):
        for day in DAYS:
            # Unknown catalog hours must never become inferred missing categories.
            mask = days[day] | (((1 << 24) - 1) ^ recorded_hours[day])
            start = datetime.fromisoformat(day).replace(tzinfo=UTC)
            for a, b in empty_spans(mask, 0, 24):
                undeclared.append(
                    dict(
                        category=name,
                        start=(start + timedelta(hours=a)).isoformat(),
                        end=(start + timedelta(hours=b)).isoformat(),
                        minutes=60 * (b - a),
                    )
                )
    return dict(
        undeclared=undeclared,
        revision=read(OUT / (DAYS[0] + ".hours.json"))["revision"],
        checked=utc(),
        publ_hours=len(hours()),
        by_day=tracked,
        categories=dict(cat),
        examples=examples,
        incomplete_gamma=incomplete_gamma,
        catalogs=len(catalogs),
        finished_files=done_files,
        expected_files_from_catalogs=seen_parts,
        all_category_hours=full_hours,
        windows=windows,
        recv_outside_partition=outside,
        available_parts_for=reported_through,
    )


def checkpoint():
    from latency.run import write_text

    data = overview()
    write_text(OUT / "latest.md", render(data))


def render(v):
    out = [
        "# 3.7 · Промежуточная проверка минут без записей в архиве",
        "",
        f"Срез {v['checked']}. Опубликованы каталоги {v['publ_hours']} из 72 часов трёх дат. Проверено {v['catalogs']} манифестов. Полностью прочитано {v['finished_files']} из {v['expected_files_from_catalogs']} перечисленных в них файлов событий; все категории покрыты в {v['all_category_hours']} часах.",
        "",
        "| Дата UTC | Манифестов / 24 | Слоты BTC 5m / найдено в Gamma | Gamma подтверждает приём заявок к началу и отсутствие закрытия до конца | Часы с полностью прочитанной криптокатегорией | Часы со всеми категориями | Несовпадение имени поколения индекса |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for day, c in v["by_day"].items():
        out.append(
            f"| {day} | {c['manifests']} | {c['registered_windows']} / {c['identified_windows']} | {c['accepted_windows']} | {c['crypto_hours']} | {c['all_categories']} | {c['index_generation_differs']} |"
        )
    for slug, m in v["incomplete_gamma"]:
        if m is None:
            out.append(
                f"\nДля слота {slug} не получено подтверждённое соответствие Gamma."
            )
        else:
            absent = [
                k for k in ("accept_ms", "close_ms", "end_ms") if m.get(k) is None
            ]
            out.append(
                f"\nДля {slug} идентификатор рынка найден, жизненный цикл полностью не подтверждён. Отсутствующие времена: {', '.join(absent) or 'нет, времена не охватывают всё окно'}."
            )
    out += [
        "",
        "## Категории и рынки",
        "",
        "Строка считается в минуте UTC её архивного приёма: биржевая метка плюс recv_lag_ms. Категория проверена в конкретном часу только после чтения всех её файлов. Внутренний разрыв рынка — последовательность целых минут без какой-либо строки между двумя наблюдаемыми минутами одного рынка в одном часу. До первой и после последней строки открытость большинства рынков неизвестна. Пропуски по обе стороны границы часа в этой мере не склеиваются.",
        "",
        "| Категория | Часов по манифесту / досчитано | Строк в манифестах / принятых внутри досчитанных часов | Минут без строк во всей категории | Рынко-часов с внутренними пустыми минутами | Наиболее длинный внутренний разрыв, мин |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, c in sorted(v["categories"].items()):
        valid = c["finished_hours"] > 0
        vs = [
            str(c[k]) if valid else "—"
            for k in (
                "category_empty_minutes",
                "market_hours_with_gap",
                "longest_bounded_hole_minutes",
            )
        ]
        out.append(
            f"| {name} | {c['declared_hours']} / {c['finished_hours']} | {c['declared_rows']} / "
            + (str(c["examined_rows"]) if valid else "—")
            + " | "
            + " | ".join(vs)
            + " |"
        )
    if v["undeclared"]:
        out += [
            "",
            "В следующих полностью проверенных часовых манифестах издатель не объявил ни одного файла указанной категории. Это измерение структуры публикации. О торговой активности площадки за эти часы оно не говорит.",
            "",
            "| Категория | От UTC включительно | До UTC исключительно | Минут в разделах |",
            "|---|---|---|---:|",
        ]
        for span in v["undeclared"]:
            out.append(
                f"| {span['category']} | {span['start']} | {span['end']} | {span['minutes']} |"
            )
    if v["examples"]:
        out += [
            "",
            "Примеры наибольших ограниченных двумя наблюдениями разрывов в досчитанных файлах. Почасовая команда воспроизведения выдаёт границы каждого интервала для каждого публичного идентификатора.",
            "",
            "| Категория | Час UTC | Condition ID | Минут без строк |",
            "|---|---|---|---:|",
        ]
        for name, example in sorted(v["examples"].items()):
            out.append(
                f"| {name} | {example['hour']} | `0x{example['cid']}` | {example['minutes']} |"
            )
    out += [
        "",
        "## Пятиминутные контракты BTC",
        "",
        "В каждой строке пять чисел показывают все полученные строки по отдельным минутам соответствующего рыночного окна. Публикация каталога сама по себе не подтверждает открытость рынка. Поле Gamma acceptingOrdersTimestamp должно предшествовать началу, endDate совпасть с концом, а closedTime — быть не раньше конца. Для подтверждённого окна безусловный ноль пустых минут устанавливается, как только в каждой из пяти минут найдена строка. Положительное число пустых минут требует проверки всех категорий. Счётчики активности пока дают нижнюю границу. Строки стакана включают book, price_change и best_bid_ask. Строки сделок имеют тип last_trade_price.",
        "",
        "| Рынок | Все пять минут окна по порядку | Минут со стаканом | Минут со сделкой | Минут без строк только в crypto | Минут без строк во всех категориях |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for w in v["windows"]:
        values = " / ".join(str(sum(x)) for x in w["per_minute"])
        out.append(
            f"| {w['slug']} | {values} | {w['book_minutes']} | {w['trade_minutes']} | "
            + ("—" if w["crypto_empty"] is None else str(w["crypto_empty"]))
            + " | "
            + ("—" if w["empty_minutes"] is None else str(w["empty_minutes"]))
            + " |"
        )
    out += [
        "",
        f"В досчитанных файлах {v['recv_outside_partition']} строк получили метку приёма за пределами соответствующего часового раздела. Ответ о состоянии самой площадки требует независимой ленты за тот же промежуток. Положительная сделка в независимой ленте подтверждает активность. Отсутствие сделки даже в полной торговой ленте не исключает появления и снятия заявок в стакане. По одному архиву фактическое бездействие площадки остаётся неизвестным.",
        "",
        "Метод, границы покрытия и команда для списка конкретных рынков с внутренними пропусками описаны в [протоколе проверки](stale_coverage.md).",
    ]
    return "\n".join(out) + "\n"


def hour_masks(hour, category):
    m = read(OUT / "manifests" / (hour + ".json"))
    files = [f for f in m["files"] if f["category"] == category]
    if not files or not all(part_path(hour, f).is_file() for f in files):
        raise ValueError("category coverage incomplete")
    return merge_markets(part(part_path(hour, f)) for f in files)


def market_gaps(stamps, category):
    # Refuse to bridge an unscanned hour. Day mode requires 24 adjacent completed hours.
    merged = {}
    for h, hour in enumerate(stamps):
        for cid, (n, mask, _, _) in hour_masks(hour, category).items():
            item = merged.setdefault(cid, [0, 0])
            item[0] += n
            item[1] |= mask << (60 * h)
    w = csv.writer(sys.stdout)
    w.writerow(
        [
            "start_utc_hour",
            "category",
            "condition_id",
            "total_received",
            "from_minute_inclusive",
            "to_minute_exclusive",
            "minutes",
        ]
    )
    for cid, (n, mask) in sorted(merged.items()):
        for a, b in between_observations(mask):
            w.writerow([stamps[0], category, "0x" + cid, n, a, b, b - a])


def main():
    p = argparse.ArgumentParser()
    interval = p.add_mutually_exclusive_group()
    interval.add_argument("--hour")
    interval.add_argument("--day", choices=DAYS)
    p.add_argument("--category")
    opts = p.parse_args()
    if (opts.hour or opts.day) and opts.category:
        stamps = (
            [opts.hour] if opts.hour else [opts.day + f"T{h:02}" for h in range(24)]
        )
        market_gaps(stamps, opts.category)
        return
    if opts.hour or opts.day or opts.category:
        p.error("supply --hour or --day with --category")
    print(render(overview()), end="")


if __name__ == "__main__":
    main()
