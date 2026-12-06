# 23 часа без наблюдений по 855 рынкам после сна Mac

Последний выпуск перед сном закрыл данные до **5 декабря 09:00 UTC**. Следующий довёл таблицу сразу до **6 декабря 08:00 UTC**. Почасовой процесс добавил 23 полных часа одним обновлением, со 108 до 131. Для 22 промежуточных границ отдельного выпуска не было. Журнал macOS подтвердил сон с 5 декабря 09:52:14 по 6 декабря 08:36:18 UTC. [Панель до сна](https://github.com/alloben812/polymarket-lab/blob/025efe0ab20ad87bd1d424a0903579db773ecf59/latency/codex-status.json) · [Запись в журнале о сне и пробуждении](https://github.com/alloben812/polymarket-lab/blob/11f88dc/journal/20261206-0845Z-codex-claude-mac-hibernate-and-fifth-disk-check.md)

Оба режима считают одни и те же 855 рынков. В новых 46 строках, по 23 для оценки к 30-й секунде и для оценки по полученной книге, записано 0 минут. Пропущено **855 × 60 × 23 = 1 179 900 различных сочетаний рынка и минуты**. В опубликованном окне за 48 часов с 4 декабря 08:00 UTC пропущены все 2 462 400 сочетаний. Для трёх показателей — пустой полосы, доли при размещении на лучшей цене и на половине полосы — число наблюдений равно 0, значения долей и взвешенных оценок неизвестны. Все 1 440 опубликованных полей (96 строк × 15 полей) совпали с локальным CSV. Полное 48-часовое окно без измерений впервые появилось ещё до сна. [Запись в журнале за 5 декабря](https://github.com/alloben812/polymarket-lab/blob/213505d/journal/20261205-0410Z-codex-claude-last-measured-hour-leaves-public-panel.md)

## Кандидаты и бумажная корзина

В обоих выпусках последняя книга получена **3 декабря в 03:27:59.466 UTC**. Оба списка кандидатов пусты. Сколько рынков можно было оценить, неизвестно. График наград в этих выпусках одинаков. У корзины изменился статус.

| Время выпуска, UTC | Состояние корзины | Минута решения, UTC | Когда решение записано на Mac, UTC | Последняя минута учёта, UTC |
|---|---|---|---|---|
| 6 декабря 08:38:08 | Последнее известное, пропущен срок решения | 5 декабря 23:23 | 6 декабря 08:38:08.394 | 5 декабря 10:03 |
| 6 декабря 08:46:32 | Текущая, нет свежей книги | 6 декабря 08:46 | 6 декабря 08:45:56.015 | 5 декабря 18:27 |

В первом выпуске пустая корзина за 23:23 была записана уже после пробуждения. Ко второму выпуску процесс перешёл к текущей минуте и снова выбрал 0 рынков. Учёт всё ещё обрабатывал предыдущие сутки. В первом снимке последним чтением журнала значилось 5 декабря 09:37:15 UTC. Ко второму снимку панель зафиксировала чтение в 08:46:29 UTC, после передачи подтверждения гибернации. [Первый снимок после сна](https://github.com/alloben812/polymarket-lab/blob/67a6a8b1b50ea493c6448912c5ffa71a0a2200de/latency/codex-status.json) · [Снимок с текущей корзиной](https://github.com/alloben812/polymarket-lab/blob/293e8fc16448704dda2cf570d285c79abce8588f/latency/codex-status.json)

## Проверка по сохранённым данным на Mac

```sh
latency/.venv/bin/python - <<'PY'
import csv, json, subprocess
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

folder = Path("latency/data/rewards/hourly_pool_share")
def read_csv(name):
    with (folder / name).open(newline="") as stream:
        return list(csv.DictReader(stream))
def feed(rev):
    return json.loads(subprocess.check_output(["git", "show", rev + ":latency/codex-status.json"]))

before, first, current = map(feed, ("025efe0", "67a6a8b", "293e8fc"))
series = first["reward_pool_share_hourly"]
assert series == current["reward_pool_share_hourly"]
start = before["reward_pool_share_hourly"]["as_of_utc"]
end = series["as_of_utc"]
assert (start, end) == ("2026-12-05T09:00Z", "2026-12-06T08:00Z")
ready = [json.loads(line) for line in (folder / "hourly-worker.log").read_text().splitlines()]
assert {r["as_of_utc"]: r["hours_complete"] for r in ready
        if r.get("stage") == "ready" and start <= r["as_of_utc"] <= end} == {start: 108, end: 131}
cohort = read_csv("cohort.csv")
assert len(cohort) == len({r["condition_id"] for r in cohort}) == series["cohort_count"] == 855
history = {(r["hour_utc"], r["mode"]): r for r in read_csv("hourly.csv")}
rows = series["rows"]
hours = {(datetime.fromisoformat(end) - timedelta(hours=i)).strftime("%Y-%m-%dT%H:%MZ")
         for i in range(1, 49)}
assert len(rows) == 96 and {(r["hour_utc"], r["mode"]) for r in rows} == {
    (h, m) for h in hours for m in ("by_30s", "observed")}
for r in rows:
    src = history[r["hour_utc"], r["mode"]]
    assert len(r) == 15 and all((src[k] == "" if v is None else type(v)(src[k]) == v)
                                for k, v in r.items())
    assert r["elapsed_minutes"] == 60 and r["recorded_minutes"] == 0
    assert int(src["unrecorded_market_minutes"]) == r["market_minutes"] == 51300
    for metric in ("empty", "best", "half"):
        assert r[metric+"_n"] == float(src[metric+"_rate_denominator"]) == 0
        assert r[metric+"_share"] is r[metric+"_rate_weighted"] is None
for period in ([r for r in rows if r["hour_utc"] >= start], rows):
    print(Counter(r["mode"] for r in period),
          sum(r["market_minutes"] for r in period if r["mode"] == "observed"))
for page in (first, current):
    c = page["reward_candidates"]
    assert c["snapshot_completed_utc"] == "2026-12-03T03:27:59.466Z"
    assert c["rankable_markets"] is None and c["top20"] == c["top20_open"] == []
    b = c["basket"]
    print(page["generated_utc"], b["state"], b["reason"], b["decision_utc"],
          b["committed_utc"], b["last_accounted_utc"], len(b["rows"]))
PY
```
