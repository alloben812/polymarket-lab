"""Reproduce the December 1 C12/C13 incident from sealed local evidence only."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from itertools import groupby
import json

from latency.rewards.capture import records
from latency.rewards.coverage_0730 import ROOT, public_minute, seal
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_receipt import HOME, minute_receipt

HOUR = int(datetime(2026, 12, 1, 20, tzinfo=UTC).timestamp()) // 60
END = HOUR + 20


def stamp(tick):
    return datetime.fromtimestamp(tick * 60, UTC).strftime("%H:%M")


def zero_runs():
    start = json.loads((ROOT / "campaign.json").read_bytes())["start_minute"]
    rows = {}
    with (ROOT / "coverage.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            tick = row["minute"]
            if start <= tick < END:
                if tick in rows:
                    raise ValueError(f"Duplicate coverage minute {tick}")
                rows[tick] = row.get("both_books")
    if sorted(rows) != list(range(start, END)):
        raise ValueError("Incomplete coverage calendar")
    runs = []
    for zero, ticks in groupby(sorted(rows), key=lambda tick: rows[tick] == 0):
        period = list(ticks)
        if zero and len(period) >= 3:
            runs.append(f"{stamp(period[0])}–{stamp(period[-1])}")
    return len(rows), sum(n is None for n in rows.values()), ", ".join(runs)


def main():
    n, unknown, runs = zero_runs()
    print("# Три минуты без зарегистрированных пар стаканов, 1 декабря 2026")
    print(
        f"\nГраница окна — 20:20 UTC, правая граница исключена. "
        f"С начала C12 учтено {n} календарных минут. Последовательности из трёх и более "
        f"явных нулей в `both_books` пришлись на {runs} UTC. В {unknown} минутах "
        "счётчик отсутствует. Эти минуты прерывают последовательность."
    )
    print(
        "\n| UTC | Обе книги / рынки | Адресные пары к :30 / запрошено | "
        "Источник решения, UTC | Пригодны А / Б / В |"
    )
    print("|---|---:|---:|---|---:|")
    digest = sha256()
    totals = defaultdict(Counter)
    listings, late, ready, after = [], [], [], []
    late_sweeps = []
    for tick in range(HOUR + 9, END):
        sweep = public_minute(tick)
        if datetime.fromisoformat(sweep["sweep_sealed_utc"]).timestamp() >= END * 60:
            late_sweeps.append(
                f"{stamp(tick)} — {sweep['sweep_sealed_utc'][11:23]} UTC"
            )
        receipt = minute_receipt(HOME, tick)
        tape = print_receipt(ROOT, tick)
        if not tape or not (
            tape["bracket_older_s"]
            < tick * 60
            < (tick + 1) * 60
            <= tape["bracket_latest_s"]
        ):
            raise ValueError(f"Unconfirmed public trade minute {tick}")
        digest.update(
            bytes.fromhex(
                sweep["minute_sha256"]
                + sweep["probe_sha256"]
                + seal(ROOT / "trades" / f"{tick}.json.zst")
            )
        )
        (ready if tape["sealed_at_ms"] < END * 60000 else after).append(tick)
        proposed, sources = [], set()
        for name in "ABV":
            account = receipt["accounts"][name]
            if (
                account["state"] != "accounted"
                or not account["public_prints_available"]
                or account["reason"] != "sealed"
                or account["source_finished_ms"] > account["evaluated_ms"]
                or account["evaluated_ms"] >= tick * 60000
            ):
                raise ValueError(f"Untimely or unavailable decision {name} {tick}")
            digest.update(
                bytes.fromhex(account["decision_blob_sha256"] + account["audit_sha256"])
            )
            if HOUR + 12 <= tick <= HOUR + 14 and (
                account["source_minute"] != tick - 2
                or not account["roster_count"]
                or any(r["eligible"] is not None for r in account["roster"])
            ):
                raise ValueError(f"Empty decision evidence differs at {name} {tick}")
            sources.add(account["source_minute"])
            proposed.append(str(sum(r["eligible"] is True for r in account["roster"])))
            for model, summary in account["models"].items():
                totals[name, model].update(
                    {
                        k: summary[k]
                        for k in ("placements", "fills", "samples", "known_samples")
                    }
                )
        if len(sources) != 1:
            raise ValueError(f"Different source minutes at {tick}")
        print(
            f"| {stamp(tick)} | {sweep['pairs']} / {sweep['eligible']} "
            f"| {sweep['accepted']} / {sweep['requested']} | {stamp(sources.pop())} "
            f"| {' / '.join(proposed)} |"
        )
        probe = receipt["probe"]
        if HOUR + 10 <= tick <= HOUR + 14:
            if probe["status"] == "late_response":
                late.append(
                    f"{stamp(tick)} на {probe['received_ms'] - probe['scheduled_ms']} мс"
                )
            elif probe["status"] != "empty_roster" or probe["requested_markets"]:
                raise ValueError(f"Unexpected targeted probe at {tick}")
        if HOUR + 10 <= tick <= HOUR + 12:
            slot = json.loads((ROOT / "slots" / f"{tick}.json").read_bytes())
            pages = Counter()
            with records(
                ROOT / "minutes" / f"{tick}.jsonl.zst", skip_books=True
            ) as packets:
                pages.update(row["type"] for row in packets)
            listings.append((stamp(tick), slot, pages))
    print(
        "\n| UTC | /current, завершён / страниц / рынков | /multi, завершён / страниц / рынков "
        "| Ошибки сборщика |"
    )
    print("|---|---|---|---|")
    for time, slot, pages in listings:

        def endpoint(name, complete):
            return f"{'да' if complete else 'нет'} / {pages[name]} / {slot[name + '_eligible']}"

        errors = ", ".join(f"{e['stage']} {e['reason']}" for e in slot["errors"])
        print(
            f"| {time} | {endpoint('current', slot['universe_closed'])} "
            f"| {endpoint('multi', slot['multi_closed'])} | {errors} |"
        )
    print(
        "\nНезависимые адресные запросы пришли позже срока — "
        + ", ".join(late)
        + ". В 20:12–20:14 во всех трёх решениях отсутствовали строки со свежим "
        "стаканом. Часовая корзина сохранилась, адресный опрос не посылал запросов. "
        "В 20:13 обе стороны вновь записаны для 8 295 из 8 296 рынков. "
        "В 20:15 счета использовали уже запечатанный снимок 20:14."
    )
    print(
        "\n| Счёт | Модель | Постановки | Исполнения | Оценки награды | Из них известных |"
    )
    print("|---|---|---:|---:|---:|---:|")
    for name, model in ((name, model) for name in "ABV" for model in "PO"):
        counts = totals[name, model]
        print(
            f"| {name} | {model} | {counts['placements']} | {counts['fills']} "
            f"| {counts['samples']} | {counts['known_samples']} |"
        )
    print(
        f"\nИтоги моделей относятся к 20:09–20:19 включительно. Публичная лента "
        f"к отсечке была запечатана по {stamp(ready[-1])} включительно. Минуты "
        f"{stamp(after[0])}–{stamp(after[-1])} проверены ретроспективно после получения ленты. "
        "Модельная награда за эту выборку не измерена. Источник задержек и "
        "ликвидность на площадке в отсутствие полученных книг неизвестны."
    )
    print(
        "\nИз общих снимков указанного окна после отсечки запечатан "
        + ", ".join(late_sweeps)
        + "."
    )
    print(
        f"\nSHA-256 входов в порядке минут (снимок, адресная проба, лента, затем "
        f"решение и учёт каждого счёта А/Б/В) — `{digest.hexdigest()}`."
    )
    print(
        "\nОфлайн-повтор из корня проекта\n\n```sh\n"
        "latency/.venv/bin/python -m latency.rewards.reports.book_gaps_2010 "
        "| cmp - latency/rewards/reports/2026-12-01-2010Z-book-gaps.md\n```"
    )


if __name__ == "__main__":
    main()
