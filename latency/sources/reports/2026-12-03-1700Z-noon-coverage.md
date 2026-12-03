# 3 декабря, 17:00 UTC. Пропущен замер цен Binance и реакции Polymarket

Проверка 4.4 пропустила полдень Нью-Йорка. В окне отбора с 16:30:00 до 17:01:30 UTC на Mac не было ни одного сегмента записи источника и рынка. Поэтому для 3 декабря неизвестны локальное время получения цены Binance, время первой смены котировки и первой сделки на Polymarket, доступный объём и результат модельной покупки. Дни, за которые удалось получить четыре цены закрытия, разобраны отдельно. [1 декабря](2026-12-01-1700Z-counters-and-strikes.md) · [2 декабря](2026-12-02-1700Z-counters-and-strikes.md)

В 16:57:38.738 UTC служба зафиксировала остановку по лимиту диска. В этом состоянии она проверяет лимит каждые пять минут до запуска отбора. В 16:57:46 UTC проект занимал 48,550 ГБ при защитном пороге 48,5 ГБ. Последний сегмент записи 4.4 завершён в 03:31:47.692 UTC. На конец окна проверены все 349 каталогов, созданных до 17:01:30, включая возможные незавершённые. [Ранее зарегистрированная остановка](../../audits/disk-guard-20261203.md) · [Условие запуска записи](../watcher.py)

В это время программа ищет дневные пороговые рынки BTC, ETH, SOL, XRP, DOGE и BNB. Состав контрактов на 17:00 установить не удалось. Последний сохранённый список 4.4 включал 185 рынков. В нём и в 8 888 карточках Gamma утреннего снимка наград не нашлось ни одного из шести искомых событий. Эти выборки относятся к утру. Число доступных контрактов и оборот в полдень неизвестны. [Правила отбора](../bindings.py)

## Проверка на Mac

За 1–3 декабря время получения цен Binance записано в двух из трёх дневных окон. Утреннюю выборку для 3 декабря можно проверить по `latency/data/rewards/minutes/29937807.jsonl.zst`, SHA-256 `381502fc40519099d0cd91163658b599262c3c12e23c670471b7005484d527ab`.

Команда читает имена каталогов и отметки окончания записи. Незапечатанный каталог тоже попадает в список для проверки. Для границ 3 декабря результат — `segments 349 overlap []`, последний закрытый сегмент — `03:31:47.692 UTC`, SHA-256 его `done.json` — `17d84631726f5d146e69c281a858592c532650cf1b3514504a2ccd19a9b4b32f`. SHA-256 последнего `manifest.json` — `29e779a3a7af6e75b615d0b1512eb97b7f2645de22452d7ba0f30e6c8fde44c5`.

```sh
latency/.venv/bin/python - <<'PY'
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

root = Path("latency/data/sources")
start = datetime(2026, 12, 3, 16, 30, tzinfo=UTC)
end = datetime(2026, 12, 3, 17, 1, 30, tzinfo=UTC)
lo, hi = (int(t.timestamp() * 1000) for t in (start, end))
assert datetime.now(UTC) > end
segments = sorted(
    (int(p.name), p) for p in root.iterdir()
    if p.is_dir() and p.name.isdecimal() and int(p.name) <= hi
)
overlap = []
last_sealed = None
for began, folder in segments:
    seal = folder / "done.json"
    if not seal.is_file():
        overlap.append((folder.name, "unsealed"))
        continue
    closed = json.loads(seal.read_bytes())["end"]
    assert began <= closed
    if closed >= lo:
        overlap.append((folder.name, closed))
    if last_sealed is None or closed > last_sealed[0]:
        last_sealed = (closed, seal)

closed, seal = last_sealed
print("segments", len(segments), "overlap", overlap)
print("last_closed_utc", datetime.fromtimestamp(closed / 1000, UTC).isoformat())
print("seal_sha256", hashlib.sha256(seal.read_bytes()).hexdigest())
PY
```
