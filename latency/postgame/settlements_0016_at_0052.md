# В 00:52 UTC вернулся резерв ещё по 21 заявке из группы 00:16

3 декабря в 00:52:00.031 UTC Mac получил официальный результат четырёх рынков, в 00:52:00.828076 бумажный движок провёл расчёт. Все 21 заявки стояли на выигравшей стороне, по каждой известны **0 купленных долей и $0 прибыли**. На 00:55:41 из исходных 202 заявок оставались без расчёта **157 на 24 рынках**. Три рынка, на которых до разрыва были доказаны покупки, всё ещё ожидали результата. [Первые три расчёта](first_settlements_0016.md) · [Исходная группа и купленные доли](gap_20261203_0016.md)

| Рынок | Результат выбранной стороны | Закрытие рынка, UTC | Заявки |
|---|---|---|---:|
| Футбол, рынок `mal1` | NO | 00:43:41.000 | 4 |
| Тот же матч, рынок `maj` | NO | 00:43:44.000 | 4 |
| Noah Johnston — Brendan McDonald | Noah Johnston | 00:47:31.681 | 8 |
| Butterfly — MOUZ NXT | Butterfly | 00:48:03.801 | 5 |

Два футбольных контракта относятся к одному матчу `cdr-maj-mal1-2026-12-02`. На обоих хватило свободных денег только счетам $5 000. На Butterfly свободные $50 нашлись также у одного из четырёх небольших счетов. В журнале остальных трёх записан отказ из-за нехватки капитала.

| Банк | Лимит | Модель очереди | Вернулся резерв | Предел дополнительной прибыли при полном исполнении за время разрыва |
|---:|---:|---|---:|---:|
| $1 000 | $0,990 | Консервативная | $100 | $1,01000 |
| $1 000 | $0,990 | С оценкой отмен | $50 | $0,50500 |
| $1 000 | $0,995 | Каждая из двух по отдельности | $50 | $0,25125 |
| $5 000 | $0,990 | Каждая из двух по отдельности | $200 | $2,02000 |
| $5 000 | $0,995 | Каждая из двух по отдельности | $200 | $1,00500 |

Последняя колонка ограничивает неизвестное исполнение при лимитах бумажной модели. Доказанная прибыль по каждой модели остаётся $0.

### Воспроизведение

Из корня репозитория. Команда сверяет четыре пары «официальная карточка / запись об исходе» в одном запечатанном сегменте, выбранные токены, все 21 проводку, размер освобождённого резерва, верхний предел и остаток группы на фиксированное время.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from decimal import Decimal as D
import json, sqlite3
from latency.book_gate.part_b_net import transfer_lock
from latency.postgame.first_fill import ROOT, read_evidence, utc
from latency.run import DATA

gap, paid, end = 1796257006085465000, 1796259120828076000, 1796259341000000000
seg = '01796259120035394000.jsonl.zst'
with transfer_lock(DATA):
    rows, hashes = read_evidence(ROOT, [(seg, i) for i in range(671, 679)])
assert hashes[seg] == 'cf21afc6185460cb4fbe89feb8e7f28ec2eef941147e9a60f9d685fc841cd9d7'
winners = {}
for i in range(671,679,2):
    m,s = rows[seg,i],rows[seg,i+1]
    assert m['kind']=='market' and m['closed'] and s['kind']=='settlement'
    assert (s['condition_id'],s['winner_token'])==(m['condition_id'],m['winner_token'])
    assert s['recv_ns']==paid and m['source_received_ms']==1796259120031
    winners[m['condition_id']]=m['winner_token']
    print(m['slug'],m['outcomes'][m['tokens'].index(m['winner_token'])],utc(m['closed_ms']*10**6))
db=sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro',uri=True)
db.execute('BEGIN')
assert db.execute('SELECT max(through) FROM segments').fetchone()[0] >= end
query="""SELECT s.cid,s.cell,s.body,p.body,m.body FROM audit s JOIN audit g USING(cid,cell)
JOIN audit p USING(cid,cell) JOIN markets m USING(cid) WHERE s.kind='settled' AND s.at_ns=? AND
s.segment=? AND g.kind='censored' AND g.at_ns=? AND p.kind='placed' AND p.at_ns<g.at_ns"""
by_cell={}
for cid,cell,settled,order,state in db.execute(query,(paid,seg,gap)):
    s,p=json.loads(settled),json.loads(order)
    held=json.loads(state)['orders'][cell]
    assert s['winner']==p['side']==winners[cid] and s['uncertain']
    assert D(s['known_shares'])==D(s['known_pnl'])==0 and held['settled_ns']==paid
    sums=by_cell.setdefault(cell,Counter())
    sums['orders']+=1
    sums['reserve']+=D(held['cash_release_floor'])
    sums['upper']+=D(held['possible_fill_upper'])*(1-D(p['price']))
for cell,v in sorted(by_cell.items()): print(cell,v['orders'],v['reserve'],v['upper'])
remaining=db.execute("""SELECT count(*),count(DISTINCT g.cid) FROM audit g WHERE
g.kind='censored' AND g.at_ns=? AND NOT EXISTS (SELECT 1 FROM audit s WHERE s.cid=g.cid AND
s.cell=g.cell AND s.kind='settled' AND s.at_ns BETWEEN g.at_ns AND ?)""",(gap,end)).fetchone()
assert sum(v['orders'] for v in by_cell.values())==21 and remaining==(157,24)
print(remaining)
PY
```

SHA-256 вывода — `622896aa135a0be9f33afa932fef7d9bb50fddd6c18bfbe1c4dd69f16790bd77`.
