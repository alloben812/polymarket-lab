# Сафта и Нугрохо — обе подтверждённые частичные покупки группы 10:19 рассчитаны

2 декабря в 12:18:27.797414 UTC бумажный движок рассчитал победу Анастасии Сафта. В группе разрыва 10:19 только у Сафта и Приски Нугрохо до пропадания ленты были подтверждённые покупки. Оба рынка выиграли. Все 16 частично купленных сценарных заявок получили выплату. Объём дополнительных исполнений во время разрыва остался неизвестен. [Разрыв 10:19](gap_1019.md) · [Сделки и расчёт Нугрохо](settlements_1125.md)

### Из чего сложилась выплата по Сафта

В 10:05:09.461471 UTC оба бумажных банка выставили заявки. В 10:09:23.938331 Mac получил публичную продажу 26,05 доли Сафта по 0,977. Перед каждой из восьми модельных заявок очередь была нулевой. Движок зачёл 26,05 доли в каждой модели по цене её собственного лимита. В 10:19:21.409675 потерялось наблюдение очереди. Mac получил победителя по WebSocket в 12:13:14.983318. Расчёт по Gamma в 12:18:27.797414 освободил в каждой модели удержанные $50 и добавил подтверждённую прибыль по Сафта.

| Лимит | Модель очереди | Прибыль по Сафта, $ | Возврат в свободные средства по Сафта, $ | Прибыль по Нугрохо, $ | Прибыль по двум подтверждённым покупкам, $ |
|---|---|---:|---:|---:|---:|
| 0,995 | Консервативная | 0,13025 | 50,13025 | 0,23870 | 0,36895 |
| 0,995 | С учётом отмен | 0,13025 | 50,13025 | 0,23870 | 0,36895 |
| 0,990 | Консервативная | 0,26050 | 50,26050 | 0,33600 | 0,59650 |
| 0,990 | С учётом отмен | 0,26050 | 50,26050 | 0,47740 | 0,73790 |

Каждая строка относится к одному сценарию. Для банков $1 000 и $5 000 суммы совпадают. Последний столбец учитывает только известные доли двух рынков.

### Остаток группы к 12:24 UTC

За окно **[12:10, 12:24) UTC** рассчитан также рынок Рохана Мехры. Mac получил исход по WebSocket в 12:09:13.799749 и провёл расчёт в 12:10:58.141875. Мехра выиграл, до разрыва было подтверждено ноль купленных долей, поэтому каждая из восьми моделей вернула $50 резерва с подтверждённой прибылью $0. К отсечке официально закрылись 26 из 32 рынков группы, или 162 из 188 затронутых сценарных заявок. На шести ещё открытых рынках оставались 26 сценарных заявок с неизвестным исполнением во время разрыва. По каждой из них до разрыва подтверждено ноль купленных долей.

Из корня проекта команда сверяет официальные строки WebSocket и Gamma, публичную сделку Сафта, выплату, количество закрытых и оставшихся заявок и сумму подтверждённой прибыли по двум рынкам в каждом из восьми сценариев. Нумерация строк запечатанных сегментов начинается с нуля. [Код проверки сделок и выплат](settlements_1036.py)

```sh
latency/.venv/bin/python - <<'PY'
from collections import defaultdict
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3
from latency.postgame.settlements_1036 import GAP, ROOT, receipt

stop = 1796214240000000000
sources = []
for ws, ws_row, catalog, row in [
    ('01796213340033919000', 23546, '01796213430001967000', 38115),
    ('01796213580028818000', 21899, '01796213880022396000', 50917),
]:
    catalog += '.jsonl.zst'
    sources.append(((ws + '.jsonl.zst', ws_row), (catalog, row - 1), (catalog, row)))
result = receipt(start=1796213400000000000, stop=stop, sources=sources)
with closing(sqlite3.connect((ROOT/'paper.sqlite').resolve().as_uri()+'?mode=ro', uri=True)) as db:
    rows = db.execute("""
        SELECT g.cid, g.cell, g.body->>'$.known_filled', s.body->>'$.known_pnl'
          FROM audit g LEFT JOIN audit s
            ON s.cid=g.cid AND s.cell=g.cell AND s.kind='settled' AND s.at_ns<?
         WHERE g.kind='censored' AND g.at_ns=? ORDER BY g.cid, g.cell
    """, (stop, GAP)).fetchall()
assert len(rows) == len({(c,k) for c,k,_,_ in rows}) == 188
groups = defaultdict(list)
pnl = defaultdict(Decimal)
for cid, cell, filled, paid in rows:
    bought = Decimal(filled) > 0
    groups[bought, paid is not None].append(cid)
    if bought:
        assert paid is not None
        pnl[cell] += Decimal(paid)
counts = sorted((bought, settled, len(cids), len(set(cids))) for (bought,settled),cids in groups.items())
assert counts == [(False,False,26,6), (False,True,146,24), (True,True,16,2)]
result['cohort_counts'] = counts
result['known_pair_pnl_usd'] = {cell: str(v) for cell,v in sorted(pnl.items())}
print(counts, result['known_pair_pnl_usd'])
print(sha256((json.dumps(result, sort_keys=True, indent=2) + '\n').encode()).hexdigest())
PY
```

Два запуска дали одинаковый SHA-256 `87cfdd567f3dd3f813cad084c50b0167f854993e120d1f278c6ab3ee18221ccf`.
