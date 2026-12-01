"""Offline audit of the four reported rate changes in the first six hours of A."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
import io
import json
from math import isclose, isfinite
from pathlib import Path

import zstandard

from .age_spread import HOUR, add, counters, read_only
from .capture import ROOT
from .competition_age import load_created_ms
from .protocol_report import multi_rate
from .quoter_engine import MINUTE
from .quoter_store import unpack

START = 29934611
END = START + 360
MIDNIGHT = (START // 1440 + 1) * 1440
FOLLOW_END = MIDNIGHT + 5 * 60 + 22  # Include the public minute of Fable's 05:21 read.
TARGETS = {
    "0x01e6036bdbc33201dd7a067a34df2a7d46000000000000000000000000000000": (
        "Cheng 2027",
        1,
    ),
    "0x01bf95f492d3930c6a45ba88045c27b1a5000000000000000000000000000000": (
        "Cheng 2026",
        1,
    ),
    "0x84fea0815385fda71ea489ab7c30029434a37e38c80580dcc93f371b103587ed": (
        "Jingle Bell Rock",
        26,
    ),
    "0xb4bd0440399a198b700190832d6083de7c21b43868cd2915ecac3266786ff412": (
        "US home <403k",
        3,
    ),
}
AGE_BANDS = ("0–2h", "2–6h", "6–24h", "1–3d", "≥3d", "unknown")
BASES = ("ledger", "public_minute_four", "midnight_scenario_four")


def iso(tick):
    return datetime.fromtimestamp(tick * 60, UTC).strftime("%Y-%m-%dT%H:%MZ")


def age_band(placed, created):
    if created is None or created > placed:
        return "unknown"
    for stop, label in zip((2, 6, 24, 72), AGE_BANDS):
        if placed - created < stop * HOUR:
            return label
    return "≥3d"


def archive_pages(root, tick):
    """Read reward pages only. The recorder writes them before metadata and books."""
    p = root / "minutes" / f"{tick}.jsonl.zst"
    slot = root / "slots" / f"{tick}.json"
    if not (p.exists() and slot.exists()):
        return {}
    seal = json.loads(slot.read_bytes())
    if seal.get("minute") != tick or p.stat().st_size != seal.get("bytes"):
        raise ValueError(f"archive/slot mismatch for {tick}")
    found = defaultdict(list)
    keys = [cid.encode() for cid in TARGETS]
    with p.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as stream:
        for raw in io.BufferedReader(stream):
            if raw.startswith(b'{"type":"start",'):
                continue
            if not raw.startswith((b'{"type":"current",', b'{"type":"multi",')):
                break
            if not any(k in raw for k in keys):
                continue
            page = json.loads(raw)
            kind = page["type"]
            for row in page["configs" if kind == "current" else "markets"]:
                cid = row["condition_id"]
                if cid in TARGETS:
                    found[cid].append((kind, page["received_ms"], row))
    return found


def observed(pages, cid, tick, cutoff, source_tick):
    """Use matching dated configs for cross-day reads, as the live decision did."""
    endpoints = defaultdict(set)
    dates = set()
    for kind, received, row in pages.get(cid, ()):
        if received > cutoff:
            continue
        if kind == "current" and source_tick // 1440 == tick // 1440:
            rate = float(row["total_daily_rate"])
        else:
            rate = multi_rate(row, tick)
        if not isfinite(rate) or rate < 0:
            raise ValueError("invalid public rate")
        endpoints[kind].add(rate)
        dates.update(
            (item["start_date"][:10], item["end_date"][:10], item["rate_per_day"])
            for item in row["rewards_config"]
        )
    values = set.union(*endpoints.values()) if endpoints else set()
    return {
        "rate": next(iter(values)) if len(values) == 1 else None,
        "endpoints": {k: sorted(v) for k, v in endpoints.items()},
        "configs": sorted(dates),
    }


def model_rate(row, rate):
    if row["share"] is None:
        return None
    if row["share"] == 0:
        return 0.0
    return rate * row["share"] / 1440 if rate is not None else None


def day_totals(samples):
    """Per-day per-market $1 floor of known samples; unknowns stay visible."""
    days = {}
    for (day, cid), bucket in samples.items():
        d = days.setdefault(day, Counter())
        d["market_days"] += 1
        d["known"] += bucket["known"]
        d["unknown"] += bucket["unknown"]
        d["gross"] += bucket["gross"]
        if bucket["gross"] >= 1:
            d["at_least_one_dollar"] += 1
            d["provisional_floor"] += bucket["gross"]
    return days


def tally(bucket, amount):
    if amount is None:
        bucket["unknown"] += 1
    else:
        bucket["known"] += 1
        bucket["gross"] += amount


def record_series(series, tick, value):
    if series and series[-1]["end"] == iso(tick) and series[-1]["value"] == value:
        series[-1]["end"] = iso(tick + 1)
    else:
        series.append({"start": iso(tick), "end": iso(tick + 1), "value": value})


def audit(root=ROOT):
    archives = {}
    trace = {cid: [] for cid in TARGETS}
    for tick in range(START - 2, FOLLOW_END):
        pages = archives[tick] = archive_pages(root, tick)
        if tick >= START:
            for cid in TARGETS:
                now = observed(pages, cid, tick, tick * MINUTE + 30_000, tick)
                record_series(trace[cid], tick, now)

    created = load_created_ms(root / "creation" / "markets.json")
    age = {
        model: {label: {**counters(), "markets": set()} for label in AGE_BANDS}
        for model in ("P", "O")
    }
    daily = {m: {b: defaultdict(Counter) for b in BASES} for m in age}
    details = {m: {cid: {} for cid in TARGETS} for m in age}
    placed_source = Counter()
    source_conflicts = []
    public_exceptions = []
    decisions = {}
    by_tick = {}
    with closing(read_only(root / "quoter" / "paper.sqlite")) as db:
        db.execute("BEGIN")
        sql = """SELECT d.minute,d.observed_ms,d.payload,a.records FROM decisions d
                 JOIN accounted a USING(minute) WHERE d.minute>=? AND d.minute<?
                 ORDER BY d.minute"""
        for tick, stamped, decision, records in db.execute(sql, (START, END)):
            d = unpack(decision)
            rows = {r["cid"]: r for r in d["rows"]}
            if rows and max(d["evaluated_ms"], stamped) >= tick * MINUTE:
                raise ValueError(f"late decision with placement rows for {tick}")
            decisions[tick] = (d["source_minute"], d["source_finished_ms"], rows)
            by_tick[tick] = unpack(records)
    if set(by_tick) != set(range(START, END)):
        raise ValueError("missing accounted minute or decision")
    for tick, records in by_tick.items():
        day = iso(tick)[:10]
        for row in records:
            kind, model, cid = row["kind"], row["model"], row["cid"]
            if kind not in ("quote", "fill", "sample"):
                continue
            placed = (
                row["placed_ms"]
                if kind == "fill"
                else row["ts_ms"] - (30_000 if kind == "sample" else 0)
            )
            source, finished, rows = decisions[placed // MINUTE]
            market = rows[cid]
            creation = market.get("created_ms")
            band = age_band(placed, created.get(cid) if creation is None else creation)
            group = age[model][band]
            group["markets"].add(cid)
            add(group, row)
            if kind != "sample":
                continue
            logged = row["reward_usd"]
            rate = row["rate"]
            rebuilt = model_rate(row, rate)
            if (
                market["rate"] != rate
                or ((logged is None) != (rebuilt is None))
                or (logged is not None and not isclose(logged, rebuilt, rel_tol=1e-12))
            ):
                raise ValueError(
                    f"sample differs from placement rate or formula at {tick}/{cid}"
                )
            amounts = [logged, logged, logged]
            if cid in TARGETS:
                current = observed(archives[tick], cid, tick, row["ts_ms"], tick)
                prior = observed(archives[source], cid, tick, finished, source)
                amounts[1] = model_rate(row, current["rate"])
                if tick >= MIDNIGHT:
                    amounts[2] = model_rate(row, TARGETS[cid][1])
                check = (
                    "missing_or_conflicting"
                    if prior["rate"] is None
                    else ("matches" if prior["rate"] == rate else "differs")
                )
                placed_source[check] += 1
                if check != "matches":
                    source_conflicts.append(
                        dict(
                            model=model,
                            cid=cid,
                            sample_utc=iso(tick),
                            source_utc=iso(source),
                            ledger_rate=rate,
                            public_endpoints=prior["endpoints"],
                        )
                    )
                if logged is not None and amounts[1] is None:
                    public_exceptions.append(
                        dict(
                            model=model,
                            cid=cid,
                            minute=iso(tick),
                            ledger_reward=logged,
                            share=row["share"],
                            endpoints=current["endpoints"],
                        )
                    )
                info = details[model][cid].setdefault(
                    day,
                    {
                        "sample_rate_series": [],
                        "current_equal": 0,
                        "current_different": 0,
                        "current_unknown": 0,
                        "source_lag_minutes": Counter(),
                        "amounts": {b: Counter() for b in BASES},
                    },
                )
                record_series(info["sample_rate_series"], tick, rate)
                info["source_lag_minutes"][tick - source] += 1
                match = (
                    "unknown"
                    if current["rate"] is None
                    else ("equal" if rate == current["rate"] else "different")
                )
                info["current_" + match] += 1
                for basis, amount in zip(BASES, amounts):
                    tally(info["amounts"][basis], amount)
            for basis, amount in zip(BASES, amounts):
                tally(daily[model][basis][(day, cid)], amount)

    for groups in age.values():
        for group in groups.values():
            group["markets"] = len(group["markets"])
    return dict(
        start=iso(START),
        end_exclusive=iso(END),
        trace_end_exclusive=iso(FOLLOW_END),
        minutes=len(by_tick),
        market_names={cid: label for cid, (label, _) in TARGETS.items()},
        reported_at_0521={cid: rate for cid, (_, rate) in TARGETS.items()},
        source_checks=dict(placed_source),
        source_conflicts=source_conflicts,
        public_exceptions=public_exceptions,
        details=details,
        age=age,
        days={
            m: {b: day_totals(s) for b, s in bases.items()}
            for m, bases in daily.items()
        },
        rates_at_second_30=trace,
        actual_exchange_earnings_usd=None,
    )


def markdown(report):
    lines = [
        "# Ставки наград по минутам и возраст рынков в первом окне А",
        "",
        "30 ноября 22:11 — 1 декабря 04:11 UTC, 360 закрытых минут. При постановке "
        "бумажная стратегия брала ставку из последней доступной запечатанной минуты. "
        "Награда за минуту равна этой ставке, умноженной на долю модели на 30-й секунде и делённой на 1440.",
        "",
        "На обоих рынках Cheng все 179 постановок после полуночи получили ставку 100 долларов в сутки "
        "в каждой модели. Та же ставка видна в публичных списках на 30-й секунде каждой из этих минут. "
        "По Cheng 2027 для одной постановки неизвестна доля. По Jingle Bell Rock и жилью после полуночи "
        "постановок не было. Замена исходной ставки ставкой, наблюдавшейся в ту же минуту, изменила "
        "известную награду после полуночи на **0 долларов** в обеих моделях.",
        "",
        "| Рынок | Минут постановки до / после 00:00 | Ставки в журнале до / после 00:00, $ в сутки "
        "| Первая увиденная конфигурация с датой 1 декабря (UTC, ставка) | Публичная ставка в 05:21 UTC |",
        "|---|---:|---|---|---:|",
    ]
    for cid, name in report["market_names"].items():
        days = report["details"]["P"][cid]
        counts = []
        rates = []
        for day in ("2026-11-30", "2026-12-01"):
            d = days.get(day, {})
            counts.append(sum(d.get("source_lag_minutes", {}).values()))
            rates.append(
                ", ".join(
                    f"{v:g}"
                    for v in sorted(
                        {v["value"] for v in d.get("sample_rate_series", [])}
                    )
                )
                or "—"
            )
        spans = report["rates_at_second_30"][cid]
        first = next(
            s for s in spans if any(x[0] == "2026-12-01" for x in s["value"]["configs"])
        )
        lines.append(
            f"| {name} | {counts[0]} / {counts[1]} | {rates[0]} / {rates[1]} "
            f"| {first['start'][11:16]}, {first['value']['rate']:g} | {spans[-1]['value']['rate']:g} |"
        )
    lines.extend(
        [
            "",
            "У Cheng 2026 ставка 100 наблюдалась по 04:45 включительно, у Cheng 2027 — по 04:55. "
            "В обоих случаях снижение до 1 впервые видно после конца окна. Это время первого получения новой ставки на Mac. "
            "Между соседними ответами точное время изменения неизвестно. Правила внутреннего расчёта площадки и фактические выплаты неизвестны.",
            "",
            "У Jingle в 00:00 наблюдалось 62, в 00:12 — 61. В 05:07 разные страницы multi содержали 59 и 30. "
            "В 05:13 current показывал 26, multi — 30. В 05:14 оба источника показали 26. "
            "У жилья в 00:00 ставка была 72, в 01:54 — 4, в 02:17 — 3, в 02:24 — 64. "
            "После нескольких изменений в 02:57 ставка снова упала до 3. Все времена указаны в UTC.",
            "",
            "### Сумма наград при тех же постановках",
            "",
            "Сравнение затрагивает только четыре указанных рынка. Для остальных использована исходная ставка "
            "при исходных долях и исполнениях. В строке «ставка в минуту» используются ответы публичных списков "
            "к 30-й секунде. Расходящиеся ответы оставляют пробу неизвестной. В сценарии с 00:00 "
            "для четырёх рынков подставлены ставки 1, 1, 26, 3, которые Фейбл увидел позднее в 05:21.",
            "",
            "| Счёт | Основа ставки | Известных / неизвестных проб | Известная сумма за 6 ч, $ "
            "| По порогу $1 на рынок и сутки, предварительно, $ |",
            "|---|---|---:|---:|---:|",
        ]
    )
    labels = ("Журнал постановок", "Ставка в минуту", "Сценарий с 00:00")
    for model, bases in report["days"].items():
        for basis, label in zip(BASES, labels):
            t = sum((Counter(day) for day in bases[basis].values()), Counter())
            lines.append(
                f"| {model} | {label} | {t['known']} / {t['unknown']} "
                f"| {t['gross']:.4f} | {t['provisional_floor']:.4f} |"
            )
    exc = report["public_exceptions"][0]
    lines.extend(
        [
            "",
            "При сценарии обратной силы для Cheng 2027 известная сумма падает с $7,9738 до $0,0797, "
            "для Cheng 2026 — с $2,5538 до $0,0255. Это уменьшает сумму за окно на $10,4223 до порога "
            "и на $10,5276 после порога в P и O. Каждая из двух известных сумм за 1 декабря в таком сценарии "
            "ниже доллара на конец окна. После 04:11 тот же рынок мог ещё набрать порог.",
            "",
            "До полуночи ставка исходного решения и ставка к 30-й секунде различались в шести "
            "пробах Jingle и пяти пробах жилья на каждом счёте. Для жилья в 23:17 публичные списки "
            f"показали 74 и 71. Исходная модельная награда за эту пробу — ${exc['ledger_reward']:.6f}. "
            "В сравнении с минутными ставками эта проба оставлена неизвестной. На сопоставимых пробах "
            "известная награда выросла на $0,01618 на счёт. В решении 23:18 котировщик использовал 71 "
            "из списка multi за 23:17. По остальным 295 пробам на каждом счёте ставка исходной минуты "
            "совпала с журналом. Подробности по дням и каждой минуте приведены в JSON.",
            "",
            "Вся таблица — модель. Порог применяется к сумме каждого рынка за календарный день UTC. "
            "30 ноября счёт начал внутри дня, 1 декабря на границе окна ещё продолжалось наблюдение. "
            "Пропущенная в журнале доля и расчёт площадки могут менять итог. Сведений о начислении биржей нет.",
            "",
            "### Возраст рынка при постановке",
            "",
            "Исходная известная награда до суточного порога. Возраст вычислен от market.createdAt. "
            "Группы включают левую границу, рынок может попасть в несколько групп по мере старения. "
            "После исполнения возраст относится к исходной постановке.",
            "",
            "| Счёт | Возраст | Разных рынков | Постановки | Исполнения / долей | Пробы с оценкой / без | "
            "Известная награда, $ |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    ages_ru = ("0–2 ч", "2–6 ч", "6–24 ч", "1–3 суток", "От 3 суток", "Неизвестен")
    for model, groups in report["age"].items():
        for group, label in zip(AGE_BANDS, ages_ru):
            b = groups[group]
            amount = (
                f"{b['gross_known_reward_usd']:.4f}"
                if b["known_reward_samples"]
                else "—"
            )
            lines.append(
                f"| {model} | {label} | {b['markets']} | {b['quotes']} | {b['fills']} / "
                f"{b['filled_shares']:g} | {b['known_reward_samples']} / {b['unknown_reward_samples']} "
                f"| {amount} |"
            )
    lines.extend(
        [
            "",
            "В первые два часа жизни пришлось 29,5% известной награды среди постановок P на рынках "
            "младше шести часов и 28,5% в O. Эти доли описывают фактически выбранную корзину одного "
            "бумажного окна. Архивный замер включал другую выборку рынков и другое правило постановки.",
            "",
            "[Метод и команда воспроизведения](../paper_rate_check_protocol.md) · "
            "[Минутные ставки, расхождения источников, суммы по дням UTC](paper-a-6h-rate-check.json)",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--format", choices=("json", "md"), default="json")
    args = cli.parse_args()
    result = audit(args.root)
    if args.format == "md":
        print(markdown(result), end="")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
