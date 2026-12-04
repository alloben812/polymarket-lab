# Дневные пороги криптовалют, 4 декабря в 17:00 UTC

Дисковая пауза второй день подряд помешала сравнить получение цены Binance на Mac с изменениями стакана и сделками на Polymarket. Из четырёх полуденных окон 1–4 декабря цены закрытия записаны в двух. За 4 декабря состав доступных контрактов, задержка реакции, исполнимый объём и результат бумажной покупки неизвестны. [Замер 1 декабря](2026-12-01-1700Z-counters-and-strikes.md) · [Замер 2 декабря](2026-12-02-1700Z-counters-and-strikes.md) · [Пропуск 3 декабря](2026-12-03-1700Z-noon-coverage.md)

Для контрактов со сроком 17:00:00 UTC регистратор отбирает рынки с 16:30:00 до 17:01:30 UTC. После окончания окна проверены все 349 каталогов 4.4, созданных до его конца. Все 349 запечатаны, ни один не пересекает окно. Последний сегмент закончился 3 декабря в 03:31:47.692 UTC. [Правило отбора](../watcher.py)

Состояние службы `disk_guard` прочитано с отметками 4 декабря 16:55:12.781 и 17:00:13.114 UTC. В 17:01:39 UTC проект занимал 48 596 852 736 байт при защитном пороге 48 500 000 000. Защита срабатывает до отбора рынков. На панели это состояние теперь подписано как пауза с неизвестным числом рынков. [Защита диска](../../disk_policy.py) · [Карточка на Mac](http://localhost:8769/?view=remaining)

## Воспроизведение на Mac

Из корня рабочего клона выполнить команду. Она отдельно выводит незакрытые каталоги, для которых нельзя установить конец записи.

```sh
latency/.venv/bin/python - <<'PY'
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

noon = datetime(2026, 12, 4, 17, tzinfo=UTC)
start = (noon - timedelta(minutes=30)).timestamp() * 1000
end = (noon + timedelta(seconds=90)).timestamp() * 1000
assert datetime.now(UTC).timestamp() * 1000 > end, "Окно ещё открыто"
root = Path("latency/data/sources")
folders = sorted(p for p in root.iterdir()
                 if p.is_dir() and p.name.isdecimal() and int(p.name) <= end)
overlap, unsealed, closed = [], [], []
for folder in folders:
    seal = folder / "done.json"
    if not seal.is_file():
        unsealed.append(folder.name)
        continue
    stop = json.loads(seal.read_bytes())["end"]
    assert int(folder.name) <= stop
    closed.append((stop, folder))
    if stop >= start:
        overlap.append(folder.name)
print("folders", len(folders), "sealed", len(closed), "unsealed", unsealed, "overlap", overlap)
stop, folder = max(closed)
print("last_end", datetime.fromtimestamp(stop / 1000, UTC).isoformat())
print("seal_sha256", sha256((folder / "done.json").read_bytes()).hexdigest())
PY
```

Вывод проверки 4 декабря в 17:01:39 UTC.

```text
folders 349 sealed 349 unsealed [] overlap []
last_end 2026-12-03T03:31:47.692000+00:00
seal_sha256 17d84631726f5d146e69c281a858592c532650cf1b3514504a2ccd19a9b4b32f
```
