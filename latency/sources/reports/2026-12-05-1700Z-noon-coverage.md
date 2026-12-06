# Дневные пороги криптовалют, 5 декабря в 17:00 UTC

**Всё окно сравнения Binance и Polymarket пришлось на сон Mac.** Для дневных порогов BTC, ETH, SOL, XRP, DOGE и BNB сборщик проверяет контракты с 16:30:00 до 17:01:30 UTC включительно. Журнал питания macOS зарегистрировал переход в сон 5 декабря в 09:52:14 UTC и выход из гибернации 6 декабря в 08:36:18 UTC. Между отметками прошло 22 ч 44 мин 4 с. Все 349 каталогов записи 4.4, созданных до конца окна, запечатаны. Последний закончился 3 декабря в 03:31:47.692 UTC. Ни один не пересекает окно 5 декабря. [Правило отбора контрактов](../watcher.py)

Из пяти окон 1–5 декабря цены закрытия удалось записать в двух. Три последних окна пропущены. За 5 декабря неизвестны число доступных контрактов, время получения цены закрытия, задержка реакции рынка, исполнимый объём и результат бумажной покупки. Автоматический отчёт за 5 декабря указывает 0 интервалов записи за сутки и 0 измеренных моментов для дневных порогов. Его текст совпал с сообщением журнала от 6 декабря 08:37 UTC. [Предыдущие четыре окна](2026-12-04-1700Z-noon-coverage.md) · [Автоматический отчёт](2026-12-05.md) · [Передача отчёта в журнал](https://github.com/alloben812/polymarket-lab/blob/08df0f0/journal/20261206-0837Z-codex-claude-c5-2026-12-05.md)

## Воспроизведение на Mac

Команда читает только метки окончания сохранённых сегментов. Границы даны в миллисекундах Unix. Для папки без метки окончания проверка прерывается до вывода о покрытии.

```sh
latency/.venv/bin/python - <<'PY'
from hashlib import sha256
from pathlib import Path
import json

start, end = 1796488200000, 1796490090000
root = Path("latency/data/sources")
folders = [p for p in root.iterdir() if p.is_dir() and p.name.isdecimal() and int(p.name) <= end]
seals = [(json.loads((p / "done.json").read_bytes())["end"], p) for p in folders]
assert all(int(p.name) <= stop for stop, p in seals)
last, folder = max(seals)
print(len(seals), sum(stop >= start for stop, _ in seals), last)
print(sha256((folder / "done.json").read_bytes()).hexdigest())
PY
# 349 0 1796268707692
# 17d84631726f5d146e69c281a858592c532650cf1b3514504a2ccd19a9b4b32f

pmset -g log | rg '^2026-12-0[56].*(Low Power Sleep|Wake from Hibernate)'
# 2026-12-05 10:52:14 +0100  Sleep  … Low Power Sleep … 81844 secs
# 2026-12-06 09:36:18 +0100  Wake   … Wake from Hibernate …
```
