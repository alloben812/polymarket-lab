# Расход диска на Mac за 8–9 декабря

За 24 часа и 0,207 с папка `latency/data` выросла на **43 204 608 байт (43,20 МБ)**. На конец суток занято **48,810 из 50 ГБ**. Суточный прирост ниже порога оповещения 3 ГБ. Все размеры приведены в десятичных единицах.

| Замер на Mac, UTC | Выделено байт |
|---|---:|
| 8 декабря 08:41:23.351298 | 48 766 599 168 |
| 9 декабря 08:41:23.557842 | 48 809 803 776 |

Во всех 96 замерах объём превышал порог приостановки записи 48,5 ГБ. На конец суток превышение составило 309 803 776 байт, до квоты осталось 1 190 196 224 байта. При проверке в 08:39 UTC по-прежнему сохранялись 3 263 файла стаканов и 3 279 файлов сделок. Каждая из трёх бумажных стратегий с 08:25 до 08:39 UTC включительно зарегистрировала по 15 решений без свежего стакана. [Предыдущие сутки](disk-seventh-day-20261208.md) · [Пороги записи](../disk_policy.py)

Команда `latency/.venv/bin/python -m latency.disk_usage observe` сняла замер сразу после суточной границы. Запрос ниже берёт первый замер по истечении полных суток и проверяет сохранённые значения.

```sh
latency/.venv/bin/python - <<'PY'
from datetime import UTC, datetime
from pathlib import Path
import json
import sqlite3
from latency.disk_policy import DATA_LIMIT, RECORDER_STOP
from latency.disk_usage import DAY, DAILY_REPORT_THRESHOLD

start = 1_796_719_283_351_298_000
db_uri = Path("latency/data/disk-observations.sqlite").resolve().as_uri() + "?mode=ro"
with sqlite3.connect(db_uri, uri=True) as db:
    end = db.execute("SELECT min(ns) FROM observations WHERE ns >= ?", (start + DAY,)).fetchone()[0]
    if end is None:
        raise SystemExit("Суточный замер ещё не записан")
    rows = db.execute("SELECT ns, allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns",
                      (start, end)).fetchall()
assert rows[0] == (start, 48_766_599_168)
sizes = [size for _, size in rows]
elapsed = end - start
growth = sizes[-1] - sizes[0]

def stamp(ns):
    seconds, fraction = divmod(ns, 1_000_000_000)
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S") + f".{fraction:09d}Z"

print(json.dumps(dict(start=stamp(start), end=stamp(end), next_boundary=stamp(end + DAY),
                      elapsed_ns=elapsed, first_bytes=sizes[0], last_bytes=sizes[-1],
                      growth_bytes=growth, growth_per_24h=round(growth * DAY / elapsed),
                      samples=len(rows), minimum=min(sizes), maximum=max(sizes),
                      above_guard=sum(size > RECORDER_STOP for size in sizes),
                      excess_bytes=sizes[-1]-RECORDER_STOP, quota_left=DATA_LIMIT-sizes[-1],
                      more_than_3gb=growth * DAY > DAILY_REPORT_THRESHOLD * elapsed), indent=2))
PY
```

```json
{
  "start": "2026-12-08T08:41:23.351298000Z",
  "end": "2026-12-09T08:41:23.557842000Z",
  "next_boundary": "2026-12-10T08:41:23.557842000Z",
  "elapsed_ns": 86400206544000,
  "first_bytes": 48766599168,
  "last_bytes": 48809803776,
  "growth_bytes": 43204608,
  "growth_per_24h": 43204505,
  "samples": 96,
  "minimum": 48766599168,
  "maximum": 48809803776,
  "above_guard": 96,
  "excess_bytes": 309803776,
  "quota_left": 1190196224,
  "more_than_3gb": false
}
```
