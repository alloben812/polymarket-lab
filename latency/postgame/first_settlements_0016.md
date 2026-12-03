# Первые три исхода после потери очереди в 00:16 UTC

К 00:40 UTC 3 декабря рассчитаны 24 из 202 бумажных заявок, потерявших наблюдаемое место в очереди. Все 24 относятся к трём теннисным рынкам. Выбранная сторона выиграла на всех трёх. До перерыва по этим заявкам подтверждено ноль купленных долей. Подтверждённая модельная прибыль на каждом из восьми счетов равна $0. [Границы перерыва и состав группы](gap_20261203_0016.md) · [Независимая проверка публичных сделок](gap_0016_public_tape.md)

| Выигравший исход | Площадка закрыла рынок, UTC | Карточка исхода получена на Mac, UTC | Расчёт модели, UTC |
|---|---:|---:|---:|
| Lillian Santos | 00:22:05.580 | 00:29:39.686 | 00:29:41.213603 |
| Joaquin Sabina | 00:29:47.666 | 00:37:20.383 | 00:37:21.858560 |
| Mariella Thamm | 00:29:47.695 | 00:37:20.383 | 00:37:21.858560 |

На каждом отдельном счёте освободилось $150 резерва за три заявки. Если бы во время пропущенной очереди купился весь указанный объём, верхняя граница прибыли по трём выигравшим исходам составила бы $1,515 при лимите $0,990 или $0,75375 при $0,995. На 00:40 ещё не получены исходы для 178 заявок на 28 рынках этой группы.

Команда из корня рабочего клона сверяет карточки и сообщения о расчёте в двух исходных сегментах, сохранённые в них времена получения и 24 проводки. SHA-256 вывода `77c0378120d2e07d8c8deef4e9765302bb4b6f725d9b038c88329821984870d6`.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from decimal import Decimal
import json
import sqlite3

from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.first_fill import ROOT, read_evidence, utc
from latency.run import DATA

gap, end = 1796257006085465000, 1796258400000000000
one, two = '01796257770009775000.jsonl.zst', '01796258220025374000.jsonl.zst'
starts = [(one, 711), (two, 4241), (two, 4243)]
refs = [(file, i + offset) for file, i in starts for offset in (0, 1)]
with transfer_lock(DATA):
    pieces, hashes = read_evidence(ROOT, refs)
cards = {}
for file, i in starts:
    m, s = pieces[file, i], pieces[file, i + 1]
    assert m['kind'] == 'market' and m['closed'] and s['kind'] == 'settlement'
    cid = m['condition_id']
    assert cid == s['condition_id'] and m['winner_token'] == s['winner_token']
    cards[cid] = (s['recv_ns'], s['winner_token'])
    print(m['outcomes'][m['tokens'].index(m['winner_token'])],
          utc(m['closed_ms'] * 10**6), utc(m['source_received_ms'] * 10**6), utc(s['recv_ns']))
print(sorted(hashes.items()))
db = sqlite3.connect((ROOT / 'paper.sqlite').as_uri()+'?mode=ro', uri=True)
db.execute('BEGIN')
assert db.execute('SELECT max(through) FROM segments').fetchone()[0] > end
members = list(db.execute("SELECT cid,cell FROM audit WHERE kind='censored' AND at_ns=?", (gap,)))
assert len(set(members)) == len(members) == 202 and len({cid for cid, cell in members}) == 31
sql = """SELECT c.cid,c.cell,c.body,s.at_ns,s.body,p.body,m.body
         FROM audit c JOIN audit s USING(cid,cell) JOIN audit p USING(cid,cell)
         JOIN markets m USING(cid)
         WHERE c.kind='censored' AND c.at_ns=? AND s.kind='settled' AND s.at_ns BETWEEN ? AND ?
           AND p.kind='placed' AND p.at_ns<c.at_ns ORDER BY c.cell,c.cid"""
groups = {}
settled = set()
for cid, cell, pre, ns, post, order, market in db.execute(sql, (gap,gap,end)):
    early, paid, placed, current = map(json.loads, (pre, post, order, market))
    assert (ns, paid['winner']) == cards[cid] == (ns, placed['side'])
    assert Decimal(early['known_filled']) == Decimal(paid['known_shares']) == Decimal(paid['known_pnl']) == 0
    assert paid['uncertain'] and (cid, cell) not in settled
    settled.add((cid, cell))
    detail = current['orders'][cell]
    assert detail['settled_ns'] == ns
    g = groups.setdefault(cell, Counter())
    g['rows'] += 1
    g['returned_reserve'] += Decimal(detail['cash_release_floor'])
    g['possible_profit_ceiling'] += Decimal(detail['possible_fill_upper']) * (1-Decimal(placed['price']))
assert len(settled) == 24 and len(groups) == 8 and all(g['rows'] == 3 for g in groups.values())
for cell, result in sorted(groups.items()):
    print(cell, result['rows'], result['returned_reserve'], result['possible_profit_ceiling'])
print('remaining orders',len(set(members)-settled),'markets',len({cid for cid,_ in set(members)-settled}))
PY
```
