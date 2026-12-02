# Расход места за вторые сутки наблюдения

С 1 декабря 18:36:45 до 2 декабря 18:39:08 UTC объём исследовательских файлов на Mac вырос **с 24,15 до 42,33 ГБ**. Чистый прирост за 24 ч 2 мин 23 с составил **18,18 ГБ**. В пересчёте на ровно сутки это **18,15 ГБ** при пороге сообщения 3 ГБ. За [предыдущие сутки](disk-first-day-20261201.json) темп составил 21,90 ГБ. Два измеренных интервала следуют один за другим и имеют одну общую граничную отметку.

У проекта осталось **6,17 ГБ до приостановки части регистраторов** и 7,67 ГБ до общей квоты 50 ГБ. На самом томе Mac свободно 672,39 ГБ. Объём посчитан по выделенным дисковым блокам в `latency/data`; повторные жёсткие ссылки на файл учтены один раз. Отдельные датированные записи занимали 898 916 352 байта при предупредительной отметке 1 200 000 000.

| За какой интервал измерен темп | Темп, ГБ/сутки | Когда будет достигнут порог 48,5 ГБ, UTC 3 декабря | На сколько раньше конца вторых спортивных суток |
|---|---:|---|---|
| 6 часов | 18,37 | 02:42:49 | 31 мин 13 с |
| 12 часов | 18,84 | 02:30:50 | 43 мин 12 с |
| 24 часа | 18,15 | 02:48:51 | 25 мин 11 с |

Прогноз предполагает сохранение каждого измеренного темпа чистого роста. Для окончания вторых суток спортивной записи 3 декабря в 03:14 UTC при этих темпах потребовалось бы ещё 0,32–0,57 ГБ сверх защитного порога. Во всех трёх сценариях вторые сутки бумажных счетов А (22:11 UTC) и Б/В (00:00 UTC) заканчиваются раньше прогнозируемой остановки. [Какие регистраторы приостанавливаются](disk-horizon-0226.md)

### Проверка

Команда читает два сохранённых замера и проверяет, что текущий замер был первым после полных суток с момента предыдущего среза.

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from datetime import datetime
import sqlite3

from latency.audits.disk_first_day import END_NS as previous
from latency.audits.disk_horizon_0226 import report
from latency.audits.disk_horizon_0455 import CUTOFFS
from latency.disk_usage import DAY, assessment
from latency.run import DATA

end = 1796236748015205000
uri = (DATA / 'disk-observations.sqlite').as_uri() + '?mode=ro'
with closing(sqlite3.connect(uri, uri=True)) as db:
    db.row_factory = sqlite3.Row
    first = db.execute('SELECT min(ns) FROM observations WHERE ns >= ?', (previous + DAY,)).fetchone()[0]
    assert first == end
    for ns in (previous, end):
        row = db.execute('SELECT * FROM observations WHERE ns = ?', (ns,)).fetchone()
        sample = assessment(db, row)
        daily = sample['daily_comparison']
        print(sample['observed_utc'], row['allocated'], daily['elapsed_seconds'],
              daily['net_change_bytes'], daily['net_change_bytes_per_24h'])

result = report(end_ns=end)
headroom = result['guard_bytes'] - result['allocated_bytes']
print('headroom', headroom, result['limit_bytes'] - result['allocated_bytes'])
now = datetime.fromisoformat(result['observed_utc'])
deadline = datetime.fromisoformat(CUTOFFS['sport_5_11'])
for row in result['scenarios_at_unchanged_net_growth']:
    guard = datetime.fromisoformat(row['projected_guard_utc'])
    needed = row['bytes_per_day'] * (deadline - now).total_seconds() / 86400
    print(row['baseline_hours'], row['projected_guard_utc'],
          round((deadline - guard).total_seconds()), round(needed - headroom))
PY
```
