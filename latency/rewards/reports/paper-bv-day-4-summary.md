# Четвёртые сутки бумажных стратегий Б и В, 4 декабря 2026 года UTC

**За 4 декабря ни одна из четырёх бумажных моделей не выставила заявку. Прибыль после комиссий определить нельзя.** Весь день у стратегий отсутствовали свежие стаканы и подтверждённая лента сделок. Без цены и объёма встречных заявок оценить продажу перенесённых долей на начало и конец суток невозможно.

Счёт Б исключает температурные рынки. Счёт В выбирает рынки, где середина спреда YES не выше $0,10 или не ниже $0,90. У каждого независимые варианты исполнения с бумажным банком по $200. Модель P засчитывает сделку сквозь цену заявки, модель O допускает также касание цены. За 24 отбора у каждой стратегии корзина неизменно оставалась пустой. Каким кандидатам хватило бы капитала при свежем стакане, неизвестно. [Почасовые отборы и остатки](paper-bv-day-4-selection.md)

| На открытие и закрытие суток | Свободно | В резерве | Себестоимость записанных долей | Рынки с записанными долями | Рынки с неопределённым количеством |
|---|---:|---:|---:|---:|---:|
| Б/P | $13,46 | $186,54 | $146,14 | 14 | 2 |
| Б/O | $14,06 | $185,94 | $160,54 | 16 | 2 |
| В/P | $6,09 | $193,91 | $7,51 | 3 | 5 |
| В/O | $15,29 | $184,71 | $68,31 | 4 | 3 |

Последние два столбца могут пересекаться. Например, на рынке могли остаться записанные доли и заявка, возможное исполнение которой пришлось на прежний разрыв. По всем четырём портфелям вместе записанные доли были на 21 разном рынке. Полный остаток был неопределён на 8 рынках. Всего учёт охватывал 26 разных рынков. Свободные средства, резерв и себестоимость остались прежними во всех 1 440 минутах каждого счёта. У В/P резерв на $186,40 превышал себестоимость записанных долей из-за возможных прежних исполнений. [Полный отчёт Б](paper-b-day-4.md) · [Полный отчёт В](paper-v-day-4.md)

За сутки реестры зарегистрировали 0 новых исполнений, комиссий и расчётов по исходам. По формуле наград каждая модель получила $0 за сутки, в том числе после порога $1 на рынок. Фактическая выплата площадки неизвестна. Исполнений для оценки через 5, 30 и 120 минут не было. Измерить долю времени внутри полосы наград при активной заявке также невозможно.

### Откуда берётся пробел

На обе стратегии приходится один общий интервал сбора с 4 декабря 00:00 до 5 декабря 00:00 UTC. Последний широкий снимок стаканов получен 3 декабря в 03:27:59.466 UTC. К началу контрольных суток ему было 20 ч 32 мин. Сборщик отметил 1 420 минут паузы из-за дисковой квоты и 20 минут защиты макроэкономического релиза с 13:20 до 13:40 UTC. Полностью подтверждённых минут ленты было 0 при обработке и 0 при повторной проверке. Реальный оборот рынков неизвестен. У Б без наблюдения ленты остались 17 рынков × 1 440 минут, у В — 9 × 1 440. В этих списках не было общих рынков. Всего пропущены 37 440 пар «рынок и минута». [Покрытие Б](paper-b-day-4-input-coverage.json) · [Покрытие В](paper-v-day-4-input-coverage.json)

В фиксированной выборке из 855 рынков за 24 полных часа ни одно из 1 231 200 наблюдений не позволяло оценить долю участников в награде. Оба способа оценки используют те же минуты и рынки. Для сравнения, 3 декабря к 30-й секунде удалось измерить конкуренцию в 91 615 случаях (7,44%), а полная лента была доступна в 204 минутах. [Отчёт за 3 декабря](paper-bv-day-3-summary.md)

### Проверка по сохранённым данным

В 00:00:04 UTC у Б и В было по 1 440 решений и 1 420 закрытых минут учёта. Последняя из этих минут появилась в обеих базах между 00:20:01.084 и 00:20:01.111 UTC. В локальном справочнике уже были даты создания для всех ранее выбранных рынков (321 из 321). За эти сутки ни одно решение не содержало цен для оценки спреда. Новых заявок для группировки по возрасту рынка не было. Повтор каждого штатного расчёта дал побайтно одинаковые JSON и Markdown. SHA-256 полного JSON для Б — `1aedfd8319fe9f7f78b0a934447faa7c11307bf7911b8515d3d66336a85e83b6`, для В — `1e10b109a2966a5825ec4f455bf6e19c928780998711c81a86f3446cb19d58f3`. [Данные Б](paper-b-day-4.json) · [Данные В](paper-v-day-4.json)

Из корня рабочего клона можно повторить сравнение. Код возврата 0 означает совпадение обоих расчётов с опубликованными файлами.

```sh
set -eo pipefail
for strategy in B V; do
    case "$strategy" in B) name=b ;; V) name=v ;; esac
    saved="latency/rewards/reports/paper-${name}-day-4"
    latency/.venv/bin/python -m latency.rewards.quoter report --strategy "$strategy" --day 4 | cmp - "$saved.json"
    latency/.venv/bin/python -m latency.rewards.paper_day_coverage --strategy "$strategy" --day 4 | cmp - "$saved-input-coverage.json"
done
```

<details>
<summary>Проверить пересечение рынков между портфелями</summary>

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from datetime import datetime, UTC
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_receipt import HOME
from latency.rewards.quoter_store import unpack
from latency.rewards.quoter_variants import account_home

start = int(datetime(2026, 12, 4, tzinfo=UTC).timestamp() // 60)
end = start + 1440
watched = {}
held, uncertain = set(), set()
for strategy in ("B", "V"):
    with closing(read_only(account_home(HOME, strategy) / "paper.sqlite")) as db:
        cursor = db.execute(
            "SELECT minute, audit FROM accounted WHERE minute>=? AND minute<? ORDER BY minute",
            (start, end),
        )
        minutes = {}
        for minute, audit_blob in cursor:
            audit = unpack(audit_blob)
            missing = set(audit["unmatched_markets"])
            assert len(missing) == len(audit["unmatched_markets"])
            assert not audit["public_prints_available"]
            minutes[minute] = missing
        assert list(minutes) == list(range(start, end))
    watched[strategy] = minutes
    for model in ("P", "O"):
        rows = audit["summary"][model]["open_inventory"]
        held.update(r["cid"] for r in rows if r["yes_shares"] or r["no_shares"])
        uncertain.update(r["cid"] for r in rows if r["uncertain"])
        print(strategy, model, len(rows), sum(bool(r["yes_shares"] or r["no_shares"]) for r in rows),
              sum(r["uncertain"] for r in rows))
both = [watched["B"][m] & watched["V"][m] for m in range(start, end)]
either = [watched["B"][m] | watched["V"][m] for m in range(start, end)]
for name, minutes in watched.items():
    print(name, len(set.union(*minutes.values())), sum(map(len, minutes.values())))
print("overlap", len(set.union(*both)), sum(map(len, both)))
print("combined", len(set.union(*either)), sum(map(len, either)))
print("held", len(held), "uncertain", len(uncertain), "either", len(held | uncertain))
PY
```

</details>
