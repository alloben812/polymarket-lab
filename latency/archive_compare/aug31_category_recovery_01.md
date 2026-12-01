# C-11 · Возвращение сообщений о сделках после 00:45 UTC 31 августа

В архиве AI, crypto, economy и elections первые сообщения о сделках следующего часа появились в **01:10 UTC**, в business — в **01:14**. В earnings за весь час ни одного сообщения о сделке. К 12:55 UTC 1 декабря готовы шесть из 17 категорий за 01:00–02:00 UTC. Для общего архива самая ранняя минута восстановления по-прежнему находится между 01:00 и 01:10 включительно. В предыдущем часу все 17 категорий были без принтов с 00:45 до 00:59. [Проверка предыдущего часа](aug31_all_categories.md)

| Категория | Последний принт в 00-м часу | Первый принт в 01-м часу | Полных минут подряд без принтов | Рынков с принтом в первую минуту возврата | Минут с принтами / котировками за 01-й час |
|---|---|---|---:|---:|---:|
| AI | 00:44 | 01:10 | 25 | 4 | 43 / 60 |
| Business | 00:44 | 01:14 | 29 | 1 | 18 / 60 |
| Crypto | 00:44 | 01:10 | 25 | 100 | 50 / 60 |
| Earnings | 00:12 | до 01:59 включительно принтов нет | ≥107 | — | 0 / 59 |
| Economy | 00:42 | 01:10 | 27 | 1 | 37 / 60 |
| Elections | 00:44 | 01:10 | 25 | 8 | 50 / 60 |

В earnings котировок также нет за 01:00, а за 01:01–01:59 они есть в каждую минуту. Значение 107 охватывает 00:13–01:59 включительно, правая граница в этом срезе неизвестна. Единица времени — минута приёма в архиве, рассчитанная как `timestamp + recv_lag_ms`. «Принт» обозначает архивное сообщение `last_trade_price`. Для времени исполнения на бирже нужен другой источник.

**Контроль 26 августа.** В первые десять минут 01-го часа принты наблюдались во всех шести категориях. Число различных рынков за 01:00–01:09 составило 11 в AI, 1 в business, 117 в crypto, 1 в earnings, 6 в economy и 55 в elections. Их первые минуты с принтами — 01:00, 01:07, 01:00, 01:04, 01:01 и 01:00 соответственно. Earnings даже на контроле дал сообщения о сделках лишь за 5 из 60 минут.

## Воспроизведение

Запустить из корня репозитория. Используются хешированная квитанция предыдущего часа и локальные сводки с минутными масками для шести фиксированных категорий обеих дат. Проверка сопоставляет каждую маску с исходным манифестом и печатает SHA-256 маски и сводки. В каждой строке указаны день, категория, предыдущая минута с принтом, первая минута с принтом после 01:00 (0 означает 01:00), число рынков с принтом в эту минуту, число минут с принтами и котировками, число разных торговавшихся рынков в первые десять минут и список минут без котировок. SHA-256 полного вывода равен `0c0df543f0de56f0df7f92ddca73b7f334fc4c00321798011ae37eb7268d5118`.

```sh
latency/.venv/bin/python - <<'PY'
from functools import reduce
from hashlib import sha256
import json
from operator import or_
from pathlib import Path

from latency.archive_compare.aug31_six_categories import group
from latency.archive_compare.aug31_trade_gap import read_sources

source = Path("latency/archive_compare/aug31_six_categories.json").read_bytes()
assert sha256(source).hexdigest() == "5860ae78679237cc07870b977bc3033b1284ff6c322ca3cae3dbfe375bce6d14"
original = json.loads(source)
categories = ("ai", "business", "crypto", "earnings", "economy", "elections")
for day, label in ((31, "source_day"), (26, "control_day")):
    for category in categories:
        old = original[label]["categories"][category]
        _, summary, mask, proof = read_sources(f"2026-08-{day:02d}T01", category)
        markets = mask["markets"]
        assert len(markets) == summary["markets"]
        assert sum(row[0] for row in markets.values()) == proof["rows"]
        quotes, trades = (reduce(or_, (row[i] for row in markets.values()), 0) for i in (2, 3))
        minutes = [i for i in range(60) if trades & (1 << i)]
        first = minutes[0] if minutes else None
        print(day, category, old["last_trade_minute_utc"], first,
              len(group(markets, 3, 1 << first)) if first is not None else 0,
              len(minutes), quotes.bit_count(), len(group(markets, 3, 1023)),
              [i for i in range(60) if not quotes & (1 << i)],
              proof["mask_sha256"], proof["summary_sha256"])
PY
```
