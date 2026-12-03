# Запас до защитной остановки близок к окончанию вторых спортивных суток

3 декабря в 01:26:11 UTC суммарный объём достиг 47 148 343 296 байт. До защитной отметки 48,5 ГБ оставалось 1 351 656 704 байта. Спортивные сутки заканчиваются в 03:14:01.531592 UTC. По темпу за последние 12 часов защитный уровень будет достигнут за 1 мин 35 с до этой отсечки, по темпу за сутки — через 29 с после неё, по шестичасовому темпу — через 5 мин 36 с после. Фактическая граница покрытия будет видна по запечатанным данным.

| Наблюдение, UTC | Свободно до 48,5 ГБ | Порог по темпу за 6 ч, UTC | За 12 ч | За 24 ч |
|---|---:|---:|---:|---:|
| 00:41 | 2,093 ГБ | 03:47:00 | 03:27:11 | 03:29:54 |
| 00:56 | 1,834 ГБ | 03:33:28 | 03:21:33 | 03:23:16 |
| 01:11 | 1,612 ГБ | 03:29:03 | 03:18:07 | 03:19:51 |
| 01:26 | 1,352 ГБ | 03:19:38 | 03:12:26 | 03:14:30 |

Это экстраполяция измеренного чистого роста, включая временные файлы. В момент проверки спортивный регистратор получал обе стороны всех 131 активного рынка. Защитный порог применяется к общему объёму данных проекта на диске. [Предыдущая оценка](disk-horizon-dec03-0041.md) · [Правило спортивного регистратора](../postgame/capture.py)

```sh
latency/.venv/bin/python - <<'PY'
from datetime import datetime
from latency.audits.disk_horizon_0226 import report
from latency.audits.disk_horizon_0455 import CUTOFFS
from latency.run import DATA
from contextlib import closing
import sqlite3

deadline = datetime.fromisoformat(CUTOFFS['sport_5_11'])
start, end = 1796258473224343000, 1796261171366474000
with closing(sqlite3.connect((DATA/'disk-observations.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
    times = [row[0] for row in db.execute(
        'SELECT ns FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns', (start, end)
    )]
assert times[0] == start and times[-1] == end
for ns in times:
    r = report(end_ns=ns)
    print(r['observed_utc'], r['allocated_bytes'], r['guard_bytes']-r['allocated_bytes'])
    for row in r['scenarios_at_unchanged_net_growth']:
        dt = datetime.fromisoformat(row['projected_guard_utc'])
        print(row['baseline_hours'], row['bytes_per_day'], dt.time(),
              round((dt-deadline).total_seconds(), 1))
PY
```

### Изменение к 02:41 UTC

С 02:11 до 02:41 накопилось ещё 147 771 392 байта, из них 40 173 568 за последние 15 минут. В 02:41:09.474 объём составлял 47 895 293 952 байта. До порога оставалось 604 706 048 байт. За три замера самый ранний прогноз сместился с 03:11:31 до 03:30:31 UTC. При сохранении измеренных темпов до конца вторых спортивных суток остаётся запас от 16 мин 30 с до 18 мин 25 с. Полноту суток можно будет определить по закрытым файлам после 03:14:01.532 UTC.

| Замер, UTC | Порог по скорости за 6 ч | За 12 ч | За 24 ч |
|---|---:|---:|---:|
| 02:11 | 03:14:06 | 03:11:58 | 03:11:31 |
| 02:26 | 03:18:31 | 03:18:17 | 03:18:01 |
| 02:41 | 03:32:26 | 03:31:18 | 03:30:31 |

```sh
latency/.venv/bin/python - <<'PY'
from latency.audits.disk_horizon_0226 import report

for stamp in (1796263883290191000, 1796264775148759000, 1796265669474682000):
    row = report(end_ns=stamp)
    times = [s['projected_guard_utc'][11:19] for s in row['scenarios_at_unchanged_net_growth']]
    print(row['observed_utc'], row['allocated_bytes'], *times)
PY
```
