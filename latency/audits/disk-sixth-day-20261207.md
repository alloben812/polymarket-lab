# Суточный прирост диска за 6–7 декабря

Между замерами прошло 24 часа и 0,172 с. Данные проекта выросли на **63 111 168 байт (63,11 МБ)**. В конце интервала они занимали **48,696 из 50 ГБ**. Прирост в пересчёте на 24 часа составил 63 111 043 байт при пороге сообщения о быстром росте 3 ГБ. Все единицы десятичные.

| Замер на Mac, UTC | Выделено байт в `latency/data` |
|---|---:|
| 2026-12-06 08:41:22.970806000 | 48 632 528 896 |
| 2026-12-07 08:41:23.142577000 | 48 695 640 064 |

Во всех 94 замерах объём превышал защитный порог записи 48,5 ГБ. На последнем замере превышение составило 195 640 064 байт, остаток до общей квоты — 1 304 359 936 байт. На проверке 08:35 UTC свежих стаканов и сделок для бумажных стратегий не поступало. [Предыдущий суточный замер](disk-fifth-day-20261206.md) · [Лимиты диска](../disk_policy.py)

Команда `latency/.venv/bin/python -m latency.disk_usage observe` записала фактический объём. Следующая проверка выбирает в SQLite первый замер спустя полные сутки после предыдущего отчёта. Её можно повторить после добавления новых наблюдений.

```sh
latency/.venv/bin/python - <<'PY'
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from latency.disk_policy import DATA_LIMIT, RECORDER_STOP
from latency.disk_usage import DAY, assessment

start = 1_796_546_482_970_806_000
uri = Path('latency/data/disk-observations.sqlite').resolve().as_uri() + '?mode=ro'
with sqlite3.connect(uri, uri=True) as db:
    db.row_factory = sqlite3.Row
    end = db.execute('SELECT min(ns) FROM observations WHERE ns >= ?', (start + DAY,)).fetchone()[0]
    if end is None:
        raise SystemExit('Полные сутки ещё не измерены')
    samples = db.execute('SELECT * FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns',
                         (start, end)).fetchall()
    first, last = samples[0], samples[-1]
    check = assessment(db, last)
    sizes = [r['allocated'] for r in samples]
    assert first['ns'] == start and first['allocated'] == 48_632_528_896
    assert check['daily_comparison']['from_allocated_bytes'] == first['allocated']
    def stamp(ns):
        return datetime.fromtimestamp(ns // 10**9, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S') + f'.{ns % 10**9:09}Z'
    print(stamp(start), stamp(end))
    print('bytes_first_last_delta', sizes[0], sizes[-1], sizes[-1] - sizes[0])
    print('elapsed_ns', end - start, 'bytes_per_24h', check['daily_comparison']['net_change_bytes_per_24h'])
    print('samples_min_max', len(samples), min(sizes), max(sizes))
    print('over_capture_guard', sum(n >= RECORDER_STOP for n in sizes), 'end_excess', sizes[-1] - RECORDER_STOP)
    print('quota_left', DATA_LIMIT - sizes[-1], 'over_3GB_per_day', check['above_daily_threshold'])
PY
```

```text
2026-12-06T08:41:22.970806000Z 2026-12-07T08:41:23.142577000Z
bytes_first_last_delta 48632528896 48695640064 63111168
elapsed_ns 86400171771000 bytes_per_24h 63111043
samples_min_max 94 48632528896 48695640064
over_capture_guard 94 end_excess 195640064
quota_left 1304359936 over_3GB_per_day False
```
