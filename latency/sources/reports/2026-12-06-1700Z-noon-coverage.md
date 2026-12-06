# Дневные пороги криптовалют, 6 декабря в 17:00 UTC

**За всё окно 16:30:00–17:01:30 UTC запись 4.4 покрыла 0 секунд из 1 890.** В этом окне сборщик отбирает дневные контракты BTC, ETH, SOL, XRP, DOGE и BNB с закрытием в полдень по Нью-Йорку. Ни один из 349 каталогов, созданных к концу окна, с ним не пересёкся. У всех каталогов есть метка окончания. Последний сегмент начался 3 декабря в 03:21:46.640 UTC и закончился в 03:31:47.692 UTC. [Отбор контрактов и запись](../watcher.py)

В течение окна на Mac прочитаны три отметки `disk_guard` из `latency/data/sources/worker-status.json`. Значения поля `at` сохранены здесь, поскольку служба обновляет этот файл при следующей проверке.

| Время отметки сборщика 6 декабря, UTC | `at`, мс Unix |
|---|---:|
| 16:32:30.051 | 1796574750051 |
| 16:42:30.708 | 1796575350708 |
| 16:57:31.587 | 1796576251587 |

Два замера занятого проектом места внутри окна дали 48 674 349 056 и 48 674 471 936 байт. Оба превышали порог 48 500 000 000 байт. Проверка диска в сборщике предшествует запросу каталога рынков. За 6 декабря остались неизвестны состав доступных контрактов, момент получения цены Binance, задержка реакции Polymarket, объём, который можно было купить, и результат покупки. Из шести окон 1–6 декабря закрывающая цена записана в двух. [Порог записи](../../disk_policy.py) · [Предыдущие пять окон](2026-12-05-1700Z-noon-coverage.md)

## Воспроизведение на Mac

Команда читает локальные квитанции сегментов и замеры диска. При отсутствии метки окончания проверка прервётся.

```sh
latency/.venv/bin/python - <<'PY'
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import json
import sqlite3

data = Path("latency/data")
close = datetime(2026, 12, 6, 17, tzinfo=UTC)
start = int((close - timedelta(minutes=30)).timestamp() * 1000)
end = int((close + timedelta(seconds=90)).timestamp() * 1000)
assert datetime.now(UTC).timestamp() * 1000 > end, "Окно ещё открыто"

def stamp(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")

folders = sorted(p for p in (data / "sources").iterdir()
                 if p.is_dir() and p.name.isdecimal() and int(p.name) <= end)
segments = []
for p in folders:
    finish = json.loads((p / "done.json").read_bytes())["end"]
    begin = int(p.name)
    assert begin <= finish
    segments.append((finish, begin, p))
finish, begin, last = max(segments)
assert json.loads((last / "manifest.json").read_bytes())["start"] == begin
print("folders, sealed, overlap", len(folders), len(segments),
      sum(finish >= start for finish, _, _ in segments))
print("last", stamp(begin), stamp(finish))
print("seal", sha256((last / "done.json").read_bytes()).hexdigest())

url = (data / "disk-observations.sqlite").resolve().as_uri() + "?mode=ro"
with sqlite3.connect(url, uri=True) as db:
    for ns, allocated in db.execute(
        "SELECT ns, allocated FROM observations WHERE ns BETWEEN ? AND ? ORDER BY ns",
        (start * 1_000_000, end * 1_000_000),
    ):
        print("allocated", stamp(ns // 1_000_000), allocated)
PY
```

Вывод проверки, начатой в 17:01:30.004 UTC после закрытия окна.

```text
folders, sealed, overlap 349 349 0
last 2026-12-03T03:21:46.640+00:00 2026-12-03T03:31:47.692+00:00
seal 17d84631726f5d146e69c281a858592c532650cf1b3514504a2ccd19a9b4b32f
allocated 2026-12-06T16:44:07.007+00:00 48674349056
allocated 2026-12-06T16:59:09.193+00:00 48674471936
```
