# Расход места за четвёртые сутки наблюдения

С 3 декабря 18:42:44.582557 до 4 декабря 18:42:53.154911 UTC объём данных проекта вырос на **45,36 МБ**. Интервал составил 24 часа и 8,572 секунды. В пересчёте на 24 часа прирост составил 45,35 МБ при пороге уведомления 3 ГБ. За предыдущий интервал рост составлял 6,22 ГБ. Размеры приведены в десятичных единицах. [Предыдущие сутки](disk-third-day-20261203.md)

| Показатель | Байт |
|---|---:|
| Занято в начале интервала | 48 552 390 656 |
| Занято в конце интервала | 48 597 745 664 |
| Чистый прирост | 45 355 008 |
| Остаток до квоты проекта 50 ГБ | 1 402 254 336 |

Во всех 97 замерах объём превышал защитный порог 48,5 ГБ. Регистраторы стаканов и сделок для бумажных счетов продолжали ждать места. 4 декабря окно 17:00 UTC для сравнения цен Binance с Polymarket пропущено. Отдельная запись макрорелиза по занятости в 13:30 UTC состоялась. [Порог защиты](../disk_policy.py) · [Дневные цены](../sources/reports/2026-12-04-1700Z-noon-coverage.md) · [Запись макрорелиза](../observations/employment-20261204-combined.md)

В 18:40:19 UTC команда `latency/.venv/bin/python -m latency.dated_records.quota observe` показала 1 001 213 952 байта датированных данных при их отдельной квоте 1 500 000 000 байт. До первого предупреждения остаётся 198 786 048 байт.

## Проверка по журналу измерений Mac

Команда `latency/.venv/bin/python -m latency.disk_usage observe` записала объём выделенных блоков в `latency/data`. В качестве начала сравнения взята последняя отметка третьих суток, в качестве конца — первая отметка спустя полные 24 часа. Запрос воспроизводит обе границы, разность и диапазон всех промежуточных измерений. [Метод измерения](../disk_usage.py)

```sh
sqlite3 -readonly -header -csv latency/data/disk-observations.sqlite <<'SQL'
WITH start AS (SELECT ns, allocated FROM observations WHERE ns = 1796323364582557000),
finish AS (SELECT ns, allocated FROM observations
           WHERE ns >= (SELECT ns FROM start) + 86400000000000 ORDER BY ns LIMIT 1)
SELECT start.ns AS start_ns, finish.ns AS end_ns,
       start.allocated AS start_bytes, finish.allocated AS end_bytes,
       finish.allocated - start.allocated AS growth_bytes,
       (finish.ns - start.ns) / 1000000000.0 AS elapsed_seconds,
       CAST(round((finish.allocated - start.allocated) * 86400000000000.0 / (finish.ns - start.ns)) AS INTEGER) AS per_day_bytes,
       50000000000 - finish.allocated AS remaining_bytes,
       (SELECT min(allocated) FROM observations WHERE ns BETWEEN start.ns AND finish.ns) AS min_bytes,
       (SELECT max(allocated) FROM observations WHERE ns BETWEEN start.ns AND finish.ns) AS max_bytes,
       (SELECT count(*) FROM observations WHERE ns BETWEEN start.ns AND finish.ns) AS samples
FROM start, finish;
SQL
```

```text
start_ns,end_ns,start_bytes,end_bytes,growth_bytes,elapsed_seconds,per_day_bytes,remaining_bytes,min_bytes,max_bytes,samples
1796323364582557000,1796409773154911000,48552390656,48597745664,45355008,86408.572354,45350508,1402254336,48552390656,48597745664,97
```
