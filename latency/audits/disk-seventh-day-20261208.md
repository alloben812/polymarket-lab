# Расход диска на Mac за 7–8 декабря

За 24 часа и 0,209 с данные проекта выросли на **70 959 104 байта (70,96 МБ)**. К концу суток они занимали **48,767 ГБ из 50 ГБ**. Прирост за полные сутки ниже порога оповещения 3 ГБ. Единицы десятичные.

| Замер на Mac, UTC | Выделено байт в `latency/data` |
|---|---:|
| 7 декабря 08:41:23.142577 | 48 695 640 064 |
| 8 декабря 08:41:23.351298 | 48 766 599 168 |

Во всех 96 замерах папка превышала защитный порог 48,5 ГБ. На конец интервала превышение составило 266 599 168 байт, до общей квоты оставалось 1 233 400 832 байта. При проверке в 08:39 UTC количество файлов стаканов и ленты не изменилось (3 263 и 3 279). У всех трёх бумажных стратегий за 08:24–08:38 UTC зарегистрировано по 15 решений без свежего стакана. [Предыдущие сутки](disk-sixth-day-20261207.md) · [Пороги записи](../disk_policy.py)

Команда `latency/.venv/bin/python -m latency.disk_usage observe` записала замер сразу после истечения суток. Запрос ниже выбирает первый фактический замер после этой границы и независимо вычисляет расход по сохранённым строкам SQLite.

```sh
latency/.venv/bin/python - <<'PY'
from datetime import datetime, UTC
from pathlib import Path
import sqlite3
from latency.disk_policy import DATA_LIMIT, RECORDER_STOP
from latency.disk_usage import DAY, DAILY_REPORT_THRESHOLD

start = 1_796_632_883_142_577_000
uri = Path('latency/data/disk-observations.sqlite').resolve().as_uri() + '?mode=ro'
with sqlite3.connect(uri, uri=True) as db:
    end = db.execute('SELECT min(ns) FROM observations WHERE ns >= ?', (start + DAY,)).fetchone()[0]
    if end is None:
        raise SystemExit('Полные сутки ещё не измерены')
    rows = db.execute('SELECT ns, allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns',
                      (start, end)).fetchall()
assert rows[0] == (start, 48_695_640_064)
sizes = [size for _, size in rows]
delta = sizes[-1] - sizes[0]
elapsed = end - start
daily = round(delta * DAY / elapsed)
def stamp(ns):
    return datetime.fromtimestamp(ns // 10**9, UTC).strftime('%Y-%m-%dT%H:%M:%S') + f'.{ns % 10**9:09}Z'
print(stamp(start), stamp(end))
print('bytes_first_last_delta', sizes[0], sizes[-1], delta)
print('elapsed_ns', elapsed, 'bytes_per_24h', daily)
print('samples_min_max', len(rows), min(sizes), max(sizes))
print('over_capture_guard', sum(n >= RECORDER_STOP for n in sizes), 'end_excess', sizes[-1] - RECORDER_STOP)
print('quota_left', DATA_LIMIT - sizes[-1], 'over_3GB_per_day', delta * DAY > DAILY_REPORT_THRESHOLD * elapsed)
PY
```

```text
2026-12-07T08:41:23.142577000Z 2026-12-08T08:41:23.351298000Z
bytes_first_last_delta 48695640064 48766599168 70959104
elapsed_ns 86400208721000 bytes_per_24h 70958933
samples_min_max 96 48695640064 48766599168
over_capture_guard 96 end_excess 266599168
quota_left 1233400832 over_3GB_per_day False
```
