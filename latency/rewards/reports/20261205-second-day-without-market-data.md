# Двое суток без ленты сделок и стаканов у бумажного котировщика

**К утру 5 декабря Mac пропустил 2 880 минут подряд по каждому из двух источников C13.** Лента сделок пропала на четыре минуты раньше стаканов. Во вторые сутки ни одна из стратегий А, Б и В не получила свежей цены ни для одного из своих 1 440 решений. В каждом часовом отборе корзины остались пустыми. По этому интервалу нельзя оценить доходность стратегии или оборот площадки.

| Источник | Начало вторых суток, UTC | Конец, не включая, UTC | Минут с данными |
|---|---|---|---:|
| Публичная лента сделок | 4 декабря 03:24 | 5 декабря 03:24 | 0 из 1 440 |
| Снимки стаканов | 4 декабря 03:28 | 5 декабря 03:28 | 0 из 1 440 |

Последняя подтверждённая минута ленты началась 3 декабря в 03:23 UTC. Последний снимок стаканов получен в 03:27:59.466 UTC. Проверка сверила хеши этих файлов и физическое отсутствие данных в двух последовательных суточных интервалах каждого источника. Для книг за вторые сутки есть все 1 440 квитанций. В 1 420 причиной пропуска указан дисковый порог, в оставшихся 20 — резерв времени под макрорелиз 4 декабря с 13:20 до 13:40 UTC. Причину пропуска ленты эти отметки не устанавливают. [Квитанции первых суток](20261204-first-day-without-market-data.md)

## Что можно измерить на 855 фиксированных рынках

За вторые сутки отсутствуют все **1 231 200** возможных пар «рынок и минута». За двое суток их **2 462 400**. Внутри второго интервала по 23 полным часам проверены 46 строк почасового CSV. В обоих режимах расчёта пропущены одни и те же 1 179 900 наблюдений за полные часы, 27 360 за первые 32 минуты и 23 940 за последние 28 минут. Число наблюдений и сумма весов для всех трёх показателей равны нулю. Доля рынков без конкурента и доля потенциальной награды неизвестны.

## Что ограничивало запись

К первому замеру после 48 часов дисковой паузы исследовательские данные занимали 48 613 027 840 байт из 50 000 000 000. Все 194 замера с момента первого превышения были выше порога остановки 48,5 ГБ. Между первыми замерами после 24 и 48 часов прошло 24 ч 15,786 с, объём вырос на 44 257 280 байт. До общей квоты оставалось 1 386 972 160 байт. [Первое превышение и условия возобновления записи](../../audits/disk-guard-20261203.md)

## Как далеко дошёл учёт

Для ленты первая сверка включала 1 422 из 1 440 минут в каждом реестре. До отсечки 5 декабря 03:06 UTC на шести бумажных счетах не зарегистрированы новые заявки, исполнения или расчёты. Для стаканов отсечка в 03:07 UTC дала 1 419 подтверждённых минут, 21 ещё ожидала проводки. Рыночные данные проверены за оба полных интервала. Итоговые остатки будут сверены после записи последней минуты во всех трёх реестрах.

```sh
set -o pipefail
latency/.venv/bin/python -m latency.rewards.reports.market_data_gap_24h tape --day 2 --ledger-end 2026-12-05T03:06Z | shasum -a 256
# 563c994478d8b396c1eb4657d982a345833a8d7f05d6e879536e2d90221f28fe
latency/.venv/bin/python -m latency.rewards.reports.market_data_gap_24h books --day 2 --ledger-end 2026-12-05T03:07Z | shasum -a 256
# 6ab96d1b203e2ccc18930140ee4c98fe6681e92338ce8a90926ef4fb63193c66
```

<details>
<summary>Сверить минутные квитанции, почасовой CSV и размер архива на Mac</summary>

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from hashlib import sha256
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.hourly_pool_share import ROOT
from latency.rewards.reports.verify_pool_hour import verify
from latency.rewards.window_coverage import minute

start, end = map(minute, ("2026-12-04T03:28Z", "2026-12-05T03:28Z"))
first_hour, last_hour = (start + 59) // 60 * 60, end // 60 * 60
digest, totals = sha256(), Counter()
with transfer_lock(DATA):
    for tick in range(start, end):
        digest.update((ROOT / "slots" / f"{tick}.json").read_bytes())
    for hour in range(first_hour, last_hour, 60):
        result = verify(hour)
        assert len(result["minutes_without_source"]) == 60
        for row in result["rows"]:
            assert row["cohort_markets"] == 855 and row["recorded_minutes"] == 0
            for metric in ("empty", "best", "half"):
                assert row[metric + "_n"] == row[metric + "_rate_denominator"] == 0
                assert row[metric + "_share"] is None and row[metric + "_rate_weighted"] is None
            totals[row["mode"]] += row["unrecorded_market_minutes"]
print(digest.hexdigest(), dict(totals), (first_hour - start) * 855, (end - last_hour) * 855)
PY
# 71ec31a6afa8d15cd1464bc3727bea16e7c36de12274bdcbb2713ecc92117df4
# by_30s 1179900, observed 1179900, края 27360 и 23940

latency/.venv/bin/python - <<'PY'
from contextlib import closing
from latency.disk_policy import RECORDER_STOP, DATA_LIMIT
from latency.disk_usage import DAY, iso
from latency.rewards.age_spread import read_only
from latency.run import DATA

with closing(read_only(DATA / "disk-observations.sqlite")) as db:
    ns, size = db.execute("SELECT ns,allocated FROM observations WHERE allocated>=? ORDER BY ns LIMIT 1", (RECORDER_STOP,)).fetchone()
    for offset in (0, DAY, 2 * DAY):
        row = db.execute("SELECT ns,allocated FROM observations WHERE ns>=? ORDER BY ns LIMIT 1", (ns + offset,)).fetchone()
        print(row[0], iso(row[0]), row[1], DATA_LIMIT - row[1])
    last = row[0]
    print(db.execute("SELECT count(*),min(allocated),sum(allocated>=?) FROM observations WHERE ns BETWEEN ? AND ?", (RECORDER_STOP, ns, last)).fetchone())
PY
# ns                   объём, байт
# 1796268467367599000   48504684544
# 1796354873030094000   48568770560
# 1796441288816258000   48613027840
# 194 замера, минимум 48504684544, все 194 на уровне порога или выше.
```

</details>
