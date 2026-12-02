# Победа Мелиха Анаватана закрыла последние заявки малого банка в группе 10:19

2 декабря в 13:16:54.642043 UTC движок рассчитал победу Мелиха Анаватана. Mac получил исход по WebSocket в 13:11:44.191838. Оба банка выставили по две заявки при цене 0,990, каждая вернула $50 удержанного резерва при нуле подтверждённых долей. Лимит 0,995 в момент решения 10:16:18.644199 не соответствовал шагу цены 0,01. Движок зарегистрировал эту причину во всех четырёх сценариях с такой ценой.

У банка $1 000 теперь известны исходы всех его заявок из группы потери очереди 10:19. Нижняя граница результата у каждой из четырёх моделей положительная. Ранее исход Валльберг закрыл последние заявки по цене 0,995, теперь Анаватан закрыл последние по 0,990. Диапазон сохраняется из-за неизвестного объёма покупок во время разрыва. Подтверждённая прибыль пришлась на Сафта и Нугрохо. [Предыдущие границы](settlements_1239.md) · [Подтверждённые покупки](settlements_1224.md)

| Банк, $ | Лимит | Модель очереди | Ещё открыто заявок | Результат группы, от–до $ |
|---:|---:|---|---:|---:|
| 1 000 | 0,990 | Консервативная | 0 | +0,59650 … +8,08000 |
| 1 000 | 0,990 | С учётом отмен | 0 | +0,73790 … +8,08000 |
| 1 000 | 0,995 | Каждая очередь | 0 | +0,36895 … +4,02000 |
| 5 000 | 0,990 | Консервативная | 4 | −149,38850 … +16,16000 |
| 5 000 | 0,990 | С учётом отмен | 4 | −149,24710 … +16,16000 |
| 5 000 | 0,995 | Каждая очередь | 3 | −149,62730 … +7,53750 |

К 13:25 известен исход 28 из 32 рынков группы 10:19, рассчитаны 174 из 188 заявок. Все 14 открытых заявок на четырёх рынках относятся к банку $5 000. Верхние границы и совместное ограничение на два рынка одного футбольного матча соответствуют [исходной оценке](gap_1019_bounds_at_1224.md).

### Девять новых исходов группы 12:45

В этом же окне выиграла выбранная сторона ещё на девяти рынках более позднего разрыва. Подтверждённый результат каждой из 44 заявок равен $0 при нуле купленных долей до пропуска. Каждая освободила $50 резерва.

| Расчёт на Mac, UTC | Победители | Заявок на каждый рынок у $1 000 / $5 000 |
|---|---|---:|
| 13:16:54.642043 | Jialin Tian, Fabiola Marino, Stijn Paardekooper, Anna Petkovic, Alessio Basile, Toufik Sahtali | 0 / 4 |
| 13:16:54.642043 | John Echeverria | 4 / 4 |
| 13:24:12.177809 | Pablo Perez Ramos | 4 / 4 |
| 13:24:12.177809 | Cindy Langlais | 0 / 4 |

На семи рынках малый банк пропустил размещение по капиталу. С каждого сценария малого банка высвободилось по $100, большого — по $450. Итого в группе 12:45 рассчитаны 112 из 300 заявок на 22 из 60 рынков. Остаются 188 заявок на 38 уникальных рынках, включая 10 подтверждённых долей NO на Gamba Osaka. [Предыдущая отсечка группы](settlements_1310.md)

Команда сверяет строки WebSocket и Gamma и бумажные решения по обеим группам в **[13:10, 13:25) UTC**. Для границ первой группы она учитывает две теннисные победы, появившиеся после базовой оценки на 12:24. Каждый рассчитанный рынок и каждый открытый рынок учитывается в своей группе один раз.

```sh
latency/.venv/bin/python - <<'PY'
from collections import defaultdict
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
import json, sqlite3
from latency.postgame.gap_1019_bounds_at_1224 import report
from latency.postgame.settlements_1036 import ROOT, receipt

start, stop = 1796217000000000000, 1796217900000000000
old_gap, new_gap = 1796206761409675000, 1796215532769377000
A, B = '01796217390000980000', '01796217840024914000'
def refs(rows):
    return [((ws+'.jsonl.zst', i), (cat+'.jsonl.zst', j-1), (cat+'.jsonl.zst', j))
            for ws, i, cat, j in rows]
old = receipt(start=start, stop=stop, sources=refs([('01796217090054597000',27511,A,57940)]))
new = receipt(start=start, stop=stop, gap_ns=new_gap,
    gap_segment='01796215530003478000.jsonl.zst', gap_reason='ConnectionClosedError',
    sources=refs([
        ('01796217000060993000',27539,A,57955), ('01796217030003417000',32143,A,57951),
        ('01796217150003476000',32210,A,57948), ('01796217150003476000',32177,A,57946),
        ('01796217270009714000',39450,A,57944), ('01796217000060993000',27540,A,57953),
        ('01796217270009714000',39433,A,57942), ('01796217480022706000',36492,B,26370),
        ('01796217810006366000',32303,B,26372)]))
base = report()
out = {'receipts':[old,new], 'counts':{}, 'cells':{}}
change = defaultdict(D)
with closing(sqlite3.connect((ROOT/'paper.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
    for gap, expected in [(old_gap,(188,32,174,28,14,4)), (new_gap,(300,60,112,22,188,38))]:
        rows = list(db.execute("""
            SELECT g.cid,g.cell,g.body->>'$.known_filled',s.cid IS NOT NULL
              FROM audit g LEFT JOIN audit s ON s.cid=g.cid AND s.cell=g.cell
               AND s.kind='settled' AND s.at_ns<?
             WHERE g.kind='censored' AND g.at_ns=? ORDER BY g.cid,g.cell
        """, (stop,gap)))
        assert len(rows) == len({(cid,k) for cid,k,_,_ in rows})
        paid = [cid for cid,_,_,yes in rows if yes]
        open_ = [cid for cid,_,_,yes in rows if not yes]
        assert set(paid).isdisjoint(open_)
        counts = len(rows),len(set(paid+open_)),len(paid),len(set(paid)),len(open_),len(set(open_))
        assert counts == expected
        out['counts'][gap] = counts
        if gap == old_gap:
            outstanding = [cell for _,cell,_,yes in rows if not yes]
        else:
            partial = [(cid,k,D(n)) for cid,k,n,yes in rows if not yes and D(n)>0]
            assert partial == [('0xc6bf6d0566eab8fd179a57cd0c98f82d6da79cd4448ab4df9163226fe26c3ba2',
                                '5000|0.990|estimated_cancels',D('10'))]
    extra = db.execute("""
        SELECT s.cell, p.body, s.body, s.cid
        FROM audit s JOIN audit g ON s.cid=g.cid AND s.cell=g.cell AND g.kind='censored' AND g.at_ns=?
        JOIN audit p ON p.cid=g.cid AND p.cell=g.cell AND p.kind='placed'
        WHERE s.kind='settled' AND s.at_ns>=? AND s.at_ns<? ORDER BY s.at_ns,s.cid,s.cell
    """,(old_gap,base['cutoff_exclusive_ns'],stop))
    resolved = set()
    for cell,placement,settlement,cid in extra:
        p, s = json.loads(placement),json.loads(settlement)
        assert p['side'] == s['winner'] and D(s['known_pnl']) == D(s['known_shares']) == 0
        resolved.add(cid)
        change[cell] += D(p['price'])*D(p['shares'])
    assert len(resolved) == 2
    for cell, row in sorted(base['cells'].items()):
        out['cells'][cell] = [outstanding.count(cell),str(row['total_pnl_low']+change[cell]),str(row['total_pnl_high'])]
print(out['counts'],out['cells'])
print(sha256((json.dumps(out, sort_keys=True, indent=2)+'\n').encode()).hexdigest())
PY
```

Два запуска дали одинаковый SHA-256 `488d9b5a1433a7d8ceb55ea65e97f85b019dbd1b2100130991ada624ba7412ea`.
