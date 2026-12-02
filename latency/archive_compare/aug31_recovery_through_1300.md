# 31 августа. После возврата в 10:40 архив получал сделки 140 минут подряд

С 12:00 по 12:59 UTC архив получил котировки и сообщения о сделках в каждую минуту. Это продлевает проверенный интервал после утреннего пропуска с 80 до **140 минут, с 10:40 до 12:59 включительно**. До возврата 248 минут подряд не было ни одного сообщения о сделке во всех 17 опубликованных категориях вместе. [Границы пропуска](aug31_morning_recovery.md) · [Предыдущие 80 минут](aug31_recovery_through_1200.md)

| Час 12:00–12:59 UTC, 17 категорий | Строк всех типов | Минут с котировками / сделками | Уникальных рынков с котировками / сделками |
|---|---:|---:|---:|
| 31 августа | 40 254 769 | 60 / 60 | 125 676 / 4 116 |
| 26 августа, ранее проверенный час | 48 522 905 | 60 / 60 | 138 531 / 4 057 |

31 августа во всех 17 категориях за час поступили и котировки, и сделки. В восьми категориях сделки наблюдались каждую минуту. В категории корпоративной отчётности (`earnings`) котировки пришли в 59 минутах из 60, в 12:16 обновлений не было. Единственная минута со сделками в этой категории — **12:50 UTC**. Эти результаты описывают покрытие архива по времени приёма.

Проверка сверяет строки и идентификаторы первичных файлов с манифестом и объединяет минутные маски по рынкам. Последняя из 17 сводок за 31 августа сохранена 2 декабря в 22:30:26 UTC. SHA-256 набора входов за 31 августа — `72711b49d704ab9c691eb1dd8ed03fcde48aeb033c5df44f42b5a937263a242a`, за 26 августа — `270d5e5734f466e765f62a30bd47830d027baff4e9a11fe89eb45ab74d232934`. [Подсчёт часового покрытия](aug26_all_categories_0500.py)

```sh
latency/.venv/bin/python - <<'PY'
import json
from functools import reduce
from hashlib import sha256
from operator import or_
from latency.archive_compare.aug26_all_categories_0500 import hour_coverage
from latency.archive_compare.aug31_trade_gap import read_sources
from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA

hour = "2026-08-31T12"
with transfer_lock(DATA):
    result = hour_coverage(hour)
    _, _, mask, _ = read_sources(hour, "earnings")
assert result["minutes_with_trades"] == list(range(60))
assert result["quote_minutes"] == 60 and len(result["published_categories"]) == 17
print(result["rows"], result["unique_quoted_cids"], result["unique_traded_cids"])
print(result["input_bundle_sha256"])
print(sha256((json.dumps(result, indent=2, sort_keys=True) + "\n").encode()).hexdigest())
quoted, traded = (reduce(or_, (r[i] for r in mask["markets"].values()), 0) for i in (2, 3))
print([m for m in range(60) if not quoted & (1 << m)], [m for m in range(60) if traded & (1 << m)])
PY
# 40254769 125676 4116
# 72711b49d704ab9c691eb1dd8ed03fcde48aeb033c5df44f42b5a937263a242a
# 5fdcf0399bc92a71873a5d5fc847986007ec1a4c788cde0c674b50be80d02a62
# [16] [50]
```
