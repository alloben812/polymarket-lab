# По трём измеренным темпам спортивная запись теперь помещается до конца вторых суток

3 декабря в 00:41:13 UTC данные занимали 46 407 159 808 байт. Запас до защитного порога 48,5 ГБ составлял 2 092 840 192 байта. Вторые сутки спортивной записи заканчиваются в 03:14:01.532 UTC. Впервые после 13:11 UTC 2 декабря все три оценки дают положительный запас к этому моменту.

| По темпу за | Чистый прирост, ГБ/сутки | Прогноз порога по замеру 00:26 UTC | По замеру 00:41 UTC | Запас ко вторым суткам по последнему замеру |
|---|---:|---:|---:|---:|
| 6 ч | 16,22 | 03:19:40 | 03:47:00 | 32 мин 59 с |
| 12 ч | 18,16 | 03:10:05 | 03:27:11 | 13 мин 09 с |
| 24 ч | 17,87 | 03:07:12 | 03:29:54 | 15 мин 53 с |

Прогноз продолжает наблюдавшийся чистый рост до порога. За последние 15 минут измеренный суммарный объём уменьшился на 65 744 896 байт. В предыдущем замере два из трёх темпов ещё указывали на остановку до окончания суток. Окончательное покрытие будет известно после 03:14 UTC. [Метод расчёта](disk_horizon_0226.py) · [Защитный порог](../disk_policy.py)

```sh
latency/.venv/bin/python - <<'PY'
from datetime import datetime
import sqlite3
from latency.audits.disk_horizon_0226 import report
from latency.audits.disk_horizon_0455 import CUTOFFS
from latency.run import DATA

start, end = 1796217072864845000, 1796258473224343000
deadline = datetime.fromisoformat(CUTOFFS['sport_5_11'])
db = sqlite3.connect((DATA/'disk-observations.sqlite').as_uri()+'?mode=ro', uri=True)
rows = list(db.execute('SELECT ns FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns', (start,end)))
assert rows[0] == (start,) and rows[-1] == (end,)
all_after = []
for (n,) in rows:
    result = report(end_ns=n)
    scenarios = result['scenarios_at_unchanged_net_growth']
    if len(scenarios) == 3 and all(datetime.fromisoformat(s['projected_guard_utc']) >= deadline for s in scenarios):
        all_after.append(n)
assert all_after == [start, end]
for (n,) in rows[-2:]:
    result = report(end_ns=n)
    print(result['observed_utc'], result['allocated_bytes'], result['guard_bytes']-result['allocated_bytes'])
    for s in result['scenarios_at_unchanged_net_growth']:
        print(s['baseline_hours'],s['bytes_per_day'],s['projected_guard_utc'])
PY
```
